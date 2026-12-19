The program keeps all entries in an arena indexed by id, so the working directory is stored as an entry id and stays correct after `mv`. Each node holds:

- a `BTreeMap` of its children, which gives byte-order sorting for `ls` and `find`;
- a cached `total`, the sum of file sizes in its subtree.

Every change to sizes walks up the ancestors (at most 100 levels) to keep `total` current, so `du` is cheap. Freed slots are reused.

Each command runs the checks in the order the spec gives:

1. unknown command
2. argument count, after removing a recognized option
3. path and size validity
4. the command's own steps

Resolution returns either an existing entry or a "new path" (parent, name, trailing-slash flag), and each command decides whether to accept it.

```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

struct Node {
    name: String,
    parent: usize,
    is_dir: bool,
    size: u64,
    total: u64,
    children: BTreeMap<String, usize>,
}

enum Res {
    Found(usize),
    New(usize, String, bool),
}

struct Fs {
    nodes: Vec<Node>,
    free: Vec<usize>,
    cwd: usize,
}

const NOENT: &str = "no such file or directory";
const NOTDIR: &str = "not a directory";

fn valid_name(s: &str) -> bool {
    let b = s.as_bytes();
    if b.is_empty() || b.len() > 32 || b[0] == b'-' || s == "." || s == ".." {
        return false;
    }
    b.iter().all(|&c| c.is_ascii_alphanumeric() || c == b'.' || c == b'_' || c == b'-')
}

fn valid_path(s: &str) -> bool {
    s.split('/').filter(|x| !x.is_empty()).all(|c| c == "." || c == ".." || valid_name(c))
}

fn valid_size(s: &str) -> Option<u64> {
    if s.is_empty() || s.len() > 10 || !s.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let v: u64 = s.parse().ok()?;
    if v > 1_000_000_000 { None } else { Some(v) }
}

impl Fs {
    fn alloc(&mut self, name: String, parent: usize, is_dir: bool, size: u64) -> usize {
        let n = Node { name, parent, is_dir, size, total: size, children: BTreeMap::new() };
        if let Some(id) = self.free.pop() {
            self.nodes[id] = n;
            id
        } else {
            self.nodes.push(n);
            self.nodes.len() - 1
        }
    }
    fn add_up(&mut self, mut p: usize, d: u64) {
        loop {
            self.nodes[p].total += d;
            if p == 0 { break; }
            p = self.nodes[p].parent;
        }
    }
    fn sub_up(&mut self, mut p: usize, d: u64) {
        loop {
            self.nodes[p].total -= d;
            if p == 0 { break; }
            p = self.nodes[p].parent;
        }
    }
    fn resolve(&self, path: &str, allow_new: bool) -> Result<Res, &'static str> {
        let comps: Vec<&str> = path.split('/').filter(|x| !x.is_empty()).collect();
        let trailing = path.ends_with('/');
        let mut cur = if path.starts_with('/') { 0 } else { self.cwd };
        for (i, &c) in comps.iter().enumerate() {
            if !self.nodes[cur].is_dir {
                return Err(NOTDIR);
            }
            if c == "." {
            } else if c == ".." {
                cur = self.nodes[cur].parent;
            } else {
                match self.nodes[cur].children.get(c) {
                    Some(&ch) => cur = ch,
                    None => {
                        if allow_new && i == comps.len() - 1 {
                            return Ok(Res::New(cur, c.to_string(), trailing));
                        }
                        return Err(NOENT);
                    }
                }
            }
        }
        if trailing && !self.nodes[cur].is_dir {
            return Err(NOTDIR);
        }
        Ok(Res::Found(cur))
    }
    fn resolve_existing(&self, path: &str) -> Result<usize, &'static str> {
        match self.resolve(path, false)? {
            Res::Found(id) => Ok(id),
            _ => Err(NOENT),
        }
    }
    fn free_subtree(&mut self, id: usize) {
        let kids: Vec<usize> = self.nodes[id].children.values().cloned().collect();
        for k in kids {
            self.free_subtree(k);
        }
        self.nodes[id].children.clear();
        self.nodes[id].name.clear();
        self.free.push(id);
    }
    // detach and free entry id from its parent
    fn remove(&mut self, id: usize) {
        let p = self.nodes[id].parent;
        let t = self.nodes[id].total;
        self.sub_up(p, t);
        let name = self.nodes[id].name.clone();
        self.nodes[p].children.remove(&name);
        self.free_subtree(id);
    }
    fn copy(&mut self, src: usize, parent: usize, name: String) -> usize {
        let (is_dir, size, total) = {
            let n = &self.nodes[src];
            (n.is_dir, n.size, n.total)
        };
        let id = self.alloc(name, parent, is_dir, size);
        self.nodes[id].total = total;
        let kids: Vec<(String, usize)> =
            self.nodes[src].children.iter().map(|(k, &v)| (k.clone(), v)).collect();
        for (k, c) in kids {
            let nc = self.copy(c, id, k.clone());
            self.nodes[id].children.insert(k, nc);
        }
        id
    }
    fn abspath(&self, mut id: usize) -> String {
        let mut names = Vec::new();
        while id != 0 {
            names.push(self.nodes[id].name.as_str());
            id = self.nodes[id].parent;
        }
        let mut s = String::new();
        for n in names.iter().rev() {
            s.push('/');
            s.push_str(n);
        }
        s
    }
    fn find_rec(&self, id: usize, cur: &mut String, out: &mut String) {
        if id == 0 {
            out.push_str("/\n");
        } else if self.nodes[id].is_dir {
            out.push_str(cur);
            out.push_str("/\n");
        } else {
            out.push_str(cur);
            out.push('\n');
        }
        for (k, &c) in self.nodes[id].children.iter() {
            let len = cur.len();
            cur.push('/');
            cur.push_str(k);
            self.find_rec(c, cur, out);
            cur.truncate(len);
        }
    }
    fn is_anc_or_self(&self, anc: usize, mut x: usize) -> bool {
        loop {
            if x == anc { return true; }
            if x == 0 { return false; }
            x = self.nodes[x].parent;
        }
    }

    fn exec(&mut self, cmd: &str, opt: bool, args: &[&str], out: &mut String) -> Result<(), &'static str> {
        match cmd {
            "pwd" => {
                let p = self.abspath(self.cwd);
                out.push_str(if p.is_empty() { "/" } else { &p });
                out.push('\n');
            }
            "cd" => {
                let id = self.resolve_existing(args[0])?;
                if !self.nodes[id].is_dir { return Err(NOTDIR); }
                self.cwd = id;
            }
            "mkdir" => {
                if !opt {
                    match self.resolve(args[0], true)? {
                        Res::Found(_) => return Err("already exists"),
                        Res::New(p, name, _) => {
                            let id = self.alloc(name.clone(), p, true, 0);
                            self.nodes[p].children.insert(name, id);
                        }
                    }
                } else {
                    let path = args[0];
                    let mut cur = if path.starts_with('/') { 0 } else { self.cwd };
                    for c in path.split('/').filter(|x| !x.is_empty()) {
                        if !self.nodes[cur].is_dir { return Err(NOTDIR); }
                        if c == "." {
                        } else if c == ".." {
                            cur = self.nodes[cur].parent;
                        } else {
                            match self.nodes[cur].children.get(c) {
                                Some(&ch) => {
                                    if !self.nodes[ch].is_dir { return Err(NOTDIR); }
                                    cur = ch;
                                }
                                None => {
                                    let id = self.alloc(c.to_string(), cur, true, 0);
                                    self.nodes[cur].children.insert(c.to_string(), id);
                                    cur = id;
                                }
                            }
                        }
                    }
                }
            }
            "touch" => {
                let size = valid_size(args[1]).unwrap();
                match self.resolve(args[0], true)? {
                    Res::Found(id) => {
                        if self.nodes[id].is_dir { return Err("is a directory"); }
                        let old = self.nodes[id].size;
                        self.nodes[id].size = size;
                        if size >= old { self.add_up(id, size - old); } else { self.sub_up(id, old - size); }
                    }
                    Res::New(p, name, tr) => {
                        if tr { return Err(NOENT); }
                        let id = self.alloc(name.clone(), p, false, size);
                        self.nodes[p].children.insert(name, id);
                        self.add_up(p, size);
                    }
                }
            }
            "rm" => {
                let id = self.resolve_existing(args[0])?;
                if !opt {
                    if self.nodes[id].is_dir { return Err("is a directory"); }
                    self.remove(id);
                } else {
                    if self.nodes[id].is_dir && self.is_anc_or_self(id, self.cwd) {
                        return Err("busy");
                    }
                    self.remove(id);
                }
            }
            "mv" | "cp" => {
                let src = self.resolve_existing(args[0])?;
                let src_dir = self.nodes[src].is_dir;
                if cmd == "cp" && !opt && src_dir { return Err("is a directory"); }
                let (t, n) = match self.resolve(args[1], true)? {
                    Res::Found(d) => {
                        if self.nodes[d].is_dir {
                            (d, self.nodes[src].name.clone())
                        } else {
                            (self.nodes[d].parent, self.nodes[d].name.clone())
                        }
                    }
                    Res::New(p, name, tr) => {
                        if tr { return Err(NOENT); }
                        (p, name)
                    }
                };
                if src_dir && self.is_anc_or_self(src, t) {
                    return Err("into own subtree");
                }
                if let Some(&e) = self.nodes[t].children.get(&n) {
                    if e == src { return Ok(()); }
                    if self.nodes[e].is_dir || src_dir { return Err("already exists"); }
                    self.remove(e);
                }
                let ts = self.nodes[src].total;
                if cmd == "mv" {
                    let op = self.nodes[src].parent;
                    self.sub_up(op, ts);
                    let oname = self.nodes[src].name.clone();
                    self.nodes[op].children.remove(&oname);
                    self.nodes[src].name = n.clone();
                    self.nodes[src].parent = t;
                    self.nodes[t].children.insert(n, src);
                    self.add_up(t, ts);
                } else {
                    let id = self.copy(src, t, n.clone());
                    self.nodes[t].children.insert(n, id);
                    self.add_up(t, ts);
                }
            }
            "ls" => {
                let p = if args.is_empty() { "." } else { args[0] };
                let id = self.resolve_existing(p)?;
                if self.nodes[id].is_dir {
                    for (k, &c) in self.nodes[id].children.iter() {
                        out.push_str(k);
                        if self.nodes[c].is_dir {
                            out.push_str("/\n");
                        } else {
                            out.push(' ');
                            out.push_str(&self.nodes[c].size.to_string());
                            out.push('\n');
                        }
                    }
                } else {
                    out.push_str(&self.nodes[id].name);
                    out.push(' ');
                    out.push_str(&self.nodes[id].size.to_string());
                    out.push('\n');
                }
            }
            "du" => {
                let p = if args.is_empty() { "." } else { args[0] };
                let id = self.resolve_existing(p)?;
                out.push_str(&self.nodes[id].total.to_string());
                out.push('\n');
            }
            "find" => {
                let p = if args.is_empty() { "." } else { args[0] };
                let id = self.resolve_existing(p)?;
                let mut cur = self.abspath(id);
                self.find_rec(id, &mut cur, out);
            }
            _ => {}
        }
        Ok(())
    }
}

fn main() {
    let mut buf = Vec::new();
    io::stdin().read_to_end(&mut buf).unwrap();
    let input = String::from_utf8_lossy(&buf);
    let mut fs = Fs {
        nodes: vec![Node {
            name: String::new(),
            parent: 0,
            is_dir: true,
            size: 0,
            total: 0,
            children: BTreeMap::new(),
        }],
        free: Vec::new(),
        cwd: 0,
    };
    let mut out = String::new();
    for line in input.lines() {
        let toks: Vec<&str> = line.split(|c| c == ' ' || c == '\t').filter(|x| !x.is_empty()).collect();
        if toks.is_empty() { continue; }
        let cmd = toks[0];
        let mut args: Vec<&str> = toks[1..].to_vec();
        let known = ["pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find"];
        if !known.contains(&cmd) {
            out.push_str(&format!("error: {}: unknown command\n", cmd));
            continue;
        }
        let mut opt = false;
        if !args.is_empty() {
            let a = args[0];
            if (cmd == "mkdir" && a == "-p") || ((cmd == "rm" || cmd == "cp") && a == "-r") {
                opt = true;
                args.remove(0);
            }
        }
        let n = args.len();
        let ok = match cmd {
            "pwd" => n == 0,
            "cd" | "mkdir" | "rm" => n == 1,
            "touch" | "mv" | "cp" => n == 2,
            _ => n <= 1,
        };
        if !ok {
            out.push_str(&format!("error: {}: usage\n", cmd));
            continue;
        }
        let mut err: Option<&str> = None;
        for (i, a) in args.iter().enumerate() {
            if cmd == "touch" && i == 1 {
                if valid_size(a).is_none() {
                    err = Some("invalid size");
                    break;
                }
            } else if !valid_path(a) {
                err = Some("invalid path");
                break;
            }
        }
        if err.is_none() {
            if let Err(e) = fs.exec(cmd, opt, &args, &mut out) {
                err = Some(e);
            }
        }
        if let Some(e) = err {
            out.push_str(&format!("error: {}: {}\n", cmd, e));
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```