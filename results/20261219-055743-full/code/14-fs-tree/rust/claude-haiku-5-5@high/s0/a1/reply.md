```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

struct Node {
    name: String,
    parent: usize,
    dir: bool,
    size: u64,
    children: BTreeMap<String, usize>,
}

struct Fs {
    nodes: Vec<Node>,
    free: Vec<usize>,
    wd: usize,
}

enum Res {
    Found(usize),
    New(usize, String, bool),
}

impl Fs {
    fn alloc(&mut self, name: String, parent: usize, dir: bool, size: u64) -> usize {
        let node = Node {
            name,
            parent,
            dir,
            size,
            children: BTreeMap::new(),
        };
        if let Some(i) = self.free.pop() {
            self.nodes[i] = node;
            i
        } else {
            self.nodes.push(node);
            self.nodes.len() - 1
        }
    }

    fn free_rec(&mut self, id: usize) {
        let ch: Vec<usize> = self.nodes[id].children.values().cloned().collect();
        self.nodes[id].children.clear();
        for c in ch {
            self.free_rec(c);
        }
        self.free.push(id);
    }

    fn remove_node(&mut self, n: usize) {
        let par = self.nodes[n].parent;
        let name = self.nodes[n].name.clone();
        self.nodes[par].children.remove(&name);
        self.free_rec(n);
    }

    fn copy_rec(&mut self, id: usize, parent: usize) -> usize {
        let name = self.nodes[id].name.clone();
        let dir = self.nodes[id].dir;
        let size = self.nodes[id].size;
        let new = self.alloc(name, parent, dir, size);
        if dir {
            let list: Vec<(String, usize)> = self.nodes[id]
                .children
                .iter()
                .map(|(k, &v)| (k.clone(), v))
                .collect();
            for (nm, c) in list {
                let nc = self.copy_rec(c, new);
                self.nodes[new].children.insert(nm, nc);
            }
        }
        new
    }

    // true if s is x or an ancestor of x
    fn is_under(&self, mut x: usize, s: usize) -> bool {
        loop {
            if x == s {
                return true;
            }
            if x == 0 {
                return false;
            }
            x = self.nodes[x].parent;
        }
    }

    fn abs_path(&self, id: usize) -> String {
        if id == 0 {
            return "/".to_string();
        }
        let mut parts: Vec<&str> = Vec::new();
        let mut x = id;
        while x != 0 {
            parts.push(&self.nodes[x].name);
            x = self.nodes[x].parent;
        }
        parts.reverse();
        let mut s = String::new();
        for p in parts {
            s.push('/');
            s.push_str(p);
        }
        s
    }

    fn resolve(&self, path: &str) -> Result<Res, &'static str> {
        let mut cur = if path.starts_with('/') { 0 } else { self.wd };
        let comps: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
        let trailing = path.ends_with('/');
        let n = comps.len();
        for (i, &c) in comps.iter().enumerate() {
            if !self.nodes[cur].dir {
                return Err("not a directory");
            }
            match c {
                "." => {}
                ".." => cur = self.nodes[cur].parent,
                name => match self.nodes[cur].children.get(name) {
                    Some(&ch) => cur = ch,
                    None => {
                        if i + 1 == n {
                            return Ok(Res::New(cur, name.to_string(), trailing));
                        } else {
                            return Err("no such file or directory");
                        }
                    }
                },
            }
        }
        if trailing && !self.nodes[cur].dir {
            return Err("not a directory");
        }
        Ok(Res::Found(cur))
    }
}

fn resolve_existing(fs: &Fs, p: &str) -> Result<usize, &'static str> {
    match fs.resolve(p)? {
        Res::Found(n) => Ok(n),
        Res::New(..) => Err("no such file or directory"),
    }
}

fn valid_name(s: &str) -> bool {
    let b = s.as_bytes();
    if b.is_empty() || b.len() > 32 {
        return false;
    }
    if b[0] == b'-' || s == "." || s == ".." {
        return false;
    }
    b.iter()
        .all(|&c| c.is_ascii_alphanumeric() || c == b'.' || c == b'_' || c == b'-')
}

fn valid_path(p: &str) -> bool {
    p.split('/')
        .filter(|s| !s.is_empty())
        .all(|c| c == "." || c == ".." || valid_name(c))
}

fn parse_size(s: &str) -> Result<u64, &'static str> {
    if s.is_empty() || s.len() > 10 || !s.bytes().all(|c| c.is_ascii_digit()) {
        return Err("invalid size");
    }
    let v: u64 = s.parse().unwrap();
    if v > 1_000_000_000 {
        return Err("invalid size");
    }
    Ok(v)
}

fn find_rec(fs: &Fs, id: usize, p: &str, out: &mut String) {
    out.push_str(p);
    if fs.nodes[id].dir && id != 0 {
        out.push('/');
    }
    out.push('\n');
    if fs.nodes[id].dir {
        for (name, &c) in fs.nodes[id].children.iter() {
            let cp = if p == "/" {
                format!("/{}", name)
            } else {
                format!("{}/{}", p, name)
            };
            find_rec(fs, c, &cp, out);
        }
    }
}

fn subtree_sum(fs: &Fs, id: usize) -> u64 {
    if !fs.nodes[id].dir {
        return fs.nodes[id].size;
    }
    let mut total = 0u64;
    for &c in fs.nodes[id].children.values() {
        total += subtree_sum(fs, c);
    }
    total
}

fn mkdir(fs: &mut Fs, path: &str, p: bool) -> Result<(), &'static str> {
    if !p {
        match fs.resolve(path)? {
            Res::Found(_) => Err("already exists"),
            Res::New(par, name, _) => {
                let id = fs.alloc(name.clone(), par, true, 0);
                fs.nodes[par].children.insert(name, id);
                Ok(())
            }
        }
    } else {
        let mut cur = if path.starts_with('/') { 0 } else { fs.wd };
        for c in path.split('/').filter(|s| !s.is_empty()) {
            match c {
                "." => {}
                ".." => cur = fs.nodes[cur].parent,
                name => {
                    let found = fs.nodes[cur].children.get(name).copied();
                    match found {
                        Some(ch) => {
                            if !fs.nodes[ch].dir {
                                return Err("not a directory");
                            }
                            cur = ch;
                        }
                        None => {
                            let id = fs.alloc(name.to_string(), cur, true, 0);
                            fs.nodes[cur].children.insert(name.to_string(), id);
                            cur = id;
                        }
                    }
                }
            }
        }
        Ok(())
    }
}

fn touch(fs: &mut Fs, path: &str, size: u64) -> Result<(), &'static str> {
    match fs.resolve(path)? {
        Res::Found(n) => {
            if fs.nodes[n].dir {
                return Err("is a directory");
            }
            fs.nodes[n].size = size;
            Ok(())
        }
        Res::New(par, name, trailing) => {
            if trailing {
                return Err("no such file or directory");
            }
            let id = fs.alloc(name.clone(), par, false, size);
            fs.nodes[par].children.insert(name, id);
            Ok(())
        }
    }
}

fn mv_cp(fs: &mut Fs, src: &str, dst: &str, is_cp: bool, r: bool) -> Result<(), &'static str> {
    let s = resolve_existing(fs, src)?;
    if is_cp && !r && fs.nodes[s].dir {
        return Err("is a directory");
    }
    let (t, nm): (usize, String) = match fs.resolve(dst)? {
        Res::Found(d) => {
            if fs.nodes[d].dir {
                (d, fs.nodes[s].name.clone())
            } else {
                (fs.nodes[d].parent, fs.nodes[d].name.clone())
            }
        }
        Res::New(p, name, trailing) => {
            if trailing {
                return Err("no such file or directory");
            }
            (p, name)
        }
    };
    if fs.nodes[s].dir && fs.is_under(t, s) {
        return Err("into own subtree");
    }
    if let Some(e) = fs.nodes[t].children.get(&nm).copied() {
        if e == s {
            return Ok(());
        }
        if fs.nodes[e].dir || fs.nodes[s].dir {
            return Err("already exists");
        }
        fs.remove_node(e);
    }
    if is_cp {
        let c = fs.copy_rec(s, t);
        fs.nodes[c].name = nm.clone();
        fs.nodes[t].children.insert(nm, c);
    } else {
        let sp = fs.nodes[s].parent;
        let oldn = fs.nodes[s].name.clone();
        fs.nodes[sp].children.remove(&oldn);
        fs.nodes[s].name = nm.clone();
        fs.nodes[s].parent = t;
        fs.nodes[t].children.insert(nm, s);
    }
    Ok(())
}

fn exec(fs: &mut Fs, out: &mut String, tk: &[&str]) -> Result<(), &'static str> {
    let cmd = tk[0];
    let known = matches!(
        cmd,
        "mkdir" | "touch" | "rm" | "mv" | "cp" | "ls" | "du" | "find" | "cd" | "pwd"
    );
    if !known {
        return Err("unknown command");
    }
    let mut args: &[&str] = &tk[1..];
    let mut opt = false;
    let optname = match cmd {
        "mkdir" => "-p",
        "rm" | "cp" => "-r",
        _ => "",
    };
    if !optname.is_empty() && !args.is_empty() && args[0] == optname {
        opt = true;
        args = &args[1..];
    }
    let (lo, hi) = match cmd {
        "pwd" => (0, 0),
        "cd" | "mkdir" | "rm" => (1, 1),
        "touch" | "mv" | "cp" => (2, 2),
        _ => (0, 1),
    };
    if args.len() < lo || args.len() > hi {
        return Err("usage");
    }
    for (i, a) in args.iter().enumerate() {
        if cmd == "touch" && i == 1 {
            parse_size(a)?;
        } else if !valid_path(a) {
            return Err("invalid path");
        }
    }
    match cmd {
        "pwd" => {
            out.push_str(&fs.abs_path(fs.wd));
            out.push('\n');
            Ok(())
        }
        "cd" => {
            let n = resolve_existing(fs, args[0])?;
            if !fs.nodes[n].dir {
                return Err("not a directory");
            }
            fs.wd = n;
            Ok(())
        }
        "mkdir" => mkdir(fs, args[0], opt),
        "touch" => {
            let size = parse_size(args[1])?;
            touch(fs, args[0], size)
        }
        "rm" => {
            let n = resolve_existing(fs, args[0])?;
            if opt {
                if fs.nodes[n].dir && fs.is_under(fs.wd, n) {
                    return Err("busy");
                }
                fs.remove_node(n);
                Ok(())
            } else {
                if fs.nodes[n].dir {
                    return Err("is a directory");
                }
                fs.remove_node(n);
                Ok(())
            }
        }
        "mv" => mv_cp(fs, args[0], args[1], false, false),
        "cp" => mv_cp(fs, args[0], args[1], true, opt),
        "ls" => {
            let n = resolve_existing(fs, args.get(0).copied().unwrap_or("."))?;
            if fs.nodes[n].dir {
                for (name, &c) in fs.nodes[n].children.iter() {
                    if fs.nodes[c].dir {
                        out.push_str(name);
                        out.push_str("/\n");
                    } else {
                        out.push_str(name);
                        out.push(' ');
                        out.push_str(&fs.nodes[c].size.to_string());
                        out.push('\n');
                    }
                }
            } else {
                out.push_str(&fs.nodes[n].name);
                out.push(' ');
                out.push_str(&fs.nodes[n].size.to_string());
                out.push('\n');
            }
            Ok(())
        }
        "du" => {
            let n = resolve_existing(fs, args.get(0).copied().unwrap_or("."))?;
            let total = subtree_sum(fs, n);
            out.push_str(&total.to_string());
            out.push('\n');
            Ok(())
        }
        "find" => {
            let n = resolve_existing(fs, args.get(0).copied().unwrap_or("."))?;
            let base = fs.abs_path(n);
            find_rec(fs, n, &base, out);
            Ok(())
        }
        _ => Err("unknown command"),
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();

    let mut fs = Fs {
        nodes: vec![Node {
            name: String::new(),
            parent: 0,
            dir: true,
            size: 0,
            children: BTreeMap::new(),
        }],
        free: Vec::new(),
        wd: 0,
    };

    let mut out = String::new();
    for line in input.lines() {
        let tokens: Vec<&str> = line
            .split(|c| c == ' ' || c == '\t')
            .filter(|s| !s.is_empty())
            .collect();
        if tokens.is_empty() {
            continue;
        }
        if let Err(reason) = exec(&mut fs, &mut out, &tokens) {
            out.push_str(&format!("error: {}: {}\n", tokens[0], reason));
        }
    }

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}
```