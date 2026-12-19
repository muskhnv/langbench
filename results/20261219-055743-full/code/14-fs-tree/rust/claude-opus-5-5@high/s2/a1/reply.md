The program keeps every entry in one arena. Each directory holds its children in a `BTreeMap`, so names come out in byte order. Removed slots go on a free list and are reused. Each directory also stores the total size of all files below it, so `du` answers immediately.

- **Keeping totals correct:** every size change (`touch`, `rm`, `mv`, `cp`) adds a delta to the parent directory and each of its ancestors up to `/`. That walk is at most 100 steps, because entries are never deeper than 100 levels.
- **Working directory:** it is stored as an entry id, not a path. After an `mv` or rename, `pwd` rebuilds the path from the parent links.
- **Path resolution:** one function returns one of three results:
  - an existing entry;
  - a new path, with its parent directory, new name and whether it ended in `/`;
  - an error reason.

  Each command then applies its own rules to that result, for example only `mkdir` accepts a new path ending in `/`.
- **Order of checks:** each command reports, in order, an unknown command name, a wrong argument count, an invalid path or size, and then its own steps.

```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

struct Node { name: String, parent: usize, dir: bool, size: i64, ch: BTreeMap<String, usize> }

enum R { Ex(usize), New(usize, String, bool) }

struct Fs { n: Vec<Node>, free: Vec<usize>, cwd: usize }

fn is_name(s: &str) -> bool {
    let b = s.as_bytes();
    if b.is_empty() || b.len() > 32 || b[0] == b'-' || s == "." || s == ".." { return false; }
    b.iter().all(|&c| c.is_ascii_alphanumeric() || c == b'.' || c == b'_' || c == b'-')
}
fn valid_path(s: &str) -> bool {
    s.split('/').filter(|c| !c.is_empty()).all(|c| c == "." || c == ".." || is_name(c))
}
const NSF: &str = "no such file or directory";
const NAD: &str = "not a directory";

impl Fs {
    fn alloc(&mut self, name: String, parent: usize, dir: bool, size: i64) -> usize {
        let nd = Node { name, parent, dir, size, ch: BTreeMap::new() };
        if let Some(i) = self.free.pop() { self.n[i] = nd; i } else { self.n.push(nd); self.n.len() - 1 }
    }
    fn add(&mut self, mut d: usize, delta: i64) {
        loop { self.n[d].size += delta; if d == 0 { break; } d = self.n[d].parent; }
    }
    fn resolve(&self, p: &str, allow_new: bool) -> Result<R, &'static str> {
        let trailing = p.ends_with('/');
        let mut cur = if p.starts_with('/') { 0 } else { self.cwd };
        let comps: Vec<&str> = p.split('/').filter(|c| !c.is_empty()).collect();
        let k = comps.len();
        for (i, c) in comps.iter().enumerate() {
            if !self.n[cur].dir { return Err(NAD); }
            if *c == "." { continue; }
            if *c == ".." { cur = self.n[cur].parent; continue; }
            match self.n[cur].ch.get(*c) {
                Some(&x) => cur = x,
                None => {
                    if i + 1 == k && allow_new { return Ok(R::New(cur, c.to_string(), trailing)); }
                    return Err(NSF);
                }
            }
        }
        if trailing && !self.n[cur].dir { return Err(NAD); }
        Ok(R::Ex(cur))
    }
    fn res_ex(&self, p: &str) -> Result<usize, &'static str> {
        match self.resolve(p, false)? { R::Ex(x) => Ok(x), _ => Err(NSF) }
    }
    fn detach(&mut self, id: usize) {
        let p = self.n[id].parent;
        let name = self.n[id].name.clone();
        self.n[p].ch.remove(&name);
        let t = self.n[id].size;
        self.add(p, -t);
    }
    fn attach(&mut self, id: usize, p: usize, name: String) {
        self.n[id].name = name.clone();
        self.n[id].parent = p;
        self.n[p].ch.insert(name, id);
        let t = self.n[id].size;
        self.add(p, t);
    }
    fn remove_subtree(&mut self, id: usize) {
        self.detach(id);
        let mut st = vec![id];
        while let Some(x) = st.pop() {
            let ch = std::mem::take(&mut self.n[x].ch);
            for (_, c) in ch { st.push(c); }
            self.free.push(x);
        }
    }
    fn copy(&mut self, src: usize, parent: usize, name: String) -> usize {
        let dir = self.n[src].dir;
        let size = self.n[src].size;
        let id = self.alloc(name, parent, dir, size);
        let kids: Vec<(String, usize)> = self.n[src].ch.iter().map(|(a, &b)| (a.clone(), b)).collect();
        for (nm, c) in kids {
            let nc = self.copy(c, id, nm.clone());
            self.n[id].ch.insert(nm, nc);
        }
        id
    }
    fn abs(&self, mut id: usize) -> String {
        let mut parts = vec![];
        while id != 0 { parts.push(self.n[id].name.as_str()); id = self.n[id].parent; }
        let mut s = String::new();
        for p in parts.iter().rev() { s.push('/'); s.push_str(p); }
        s
    }
    fn find(&self, id: usize, path: &mut String, out: &mut String) {
        if id == 0 { out.push_str("/\n"); } else {
            out.push_str(path);
            if self.n[id].dir { out.push('/'); }
            out.push('\n');
        }
        let l = path.len();
        for (nm, &c) in self.n[id].ch.iter() {
            path.push('/'); path.push_str(nm);
            self.find(c, path, out);
            path.truncate(l);
        }
    }

    fn exec(&mut self, cmd: &str, args: Vec<&str>, out: &mut String) -> Result<(), &'static str> {
        let mut args = args;
        let mut opt = false;
        let optname = match cmd { "mkdir" => "-p", "rm" | "cp" => "-r", _ => "" };
        if !optname.is_empty() && !args.is_empty() && args[0] == optname { opt = true; args.remove(0); }
        let na = args.len();
        let ok = match cmd {
            "pwd" => na == 0,
            "cd" | "mkdir" | "rm" => na == 1,
            "touch" | "mv" | "cp" => na == 2,
            _ => na <= 1,
        };
        if !ok { return Err("usage"); }
        // validation
        if cmd == "touch" {
            if !valid_path(args[0]) { return Err("invalid path"); }
            let s = args[1];
            let b = s.as_bytes();
            if b.is_empty() || b.len() > 10 || !b.iter().all(|c| c.is_ascii_digit()) { return Err("invalid size"); }
            let v: u64 = s.parse().unwrap();
            if v > 1_000_000_000 { return Err("invalid size"); }
        } else {
            for a in &args { if !valid_path(a) { return Err("invalid path"); } }
        }
        match cmd {
            "pwd" => {
                let s = self.abs(self.cwd);
                out.push_str(if s.is_empty() { "/" } else { &s });
                out.push('\n');
            }
            "cd" => {
                let x = self.res_ex(args[0])?;
                if !self.n[x].dir { return Err(NAD); }
                self.cwd = x;
            }
            "mkdir" => {
                if opt {
                    let p = args[0];
                    let mut cur = if p.starts_with('/') { 0 } else { self.cwd };
                    for c in p.split('/').filter(|c| !c.is_empty()) {
                        if !self.n[cur].dir { return Err(NAD); }
                        if c == "." { continue; }
                        if c == ".." { cur = self.n[cur].parent; continue; }
                        match self.n[cur].ch.get(c) {
                            Some(&x) => { if !self.n[x].dir { return Err(NAD); } cur = x; }
                            None => {
                                let id = self.alloc(c.to_string(), cur, true, 0);
                                self.n[cur].ch.insert(c.to_string(), id);
                                cur = id;
                            }
                        }
                    }
                } else {
                    match self.resolve(args[0], true)? {
                        R::Ex(_) => return Err("already exists"),
                        R::New(p, name, _) => {
                            let id = self.alloc(name.clone(), p, true, 0);
                            self.n[p].ch.insert(name, id);
                        }
                    }
                }
            }
            "touch" => {
                let v: i64 = args[1].parse().unwrap();
                match self.resolve(args[0], true)? {
                    R::Ex(x) => {
                        if self.n[x].dir { return Err("is a directory"); }
                        let d = v - self.n[x].size;
                        self.n[x].size = v;
                        let p = self.n[x].parent;
                        self.add(p, d);
                    }
                    R::New(p, name, tr) => {
                        if tr { return Err(NSF); }
                        let id = self.alloc(name.clone(), p, false, v);
                        self.n[p].ch.insert(name, id);
                        self.add(p, v);
                    }
                }
            }
            "rm" => {
                let x = self.res_ex(args[0])?;
                if self.n[x].dir {
                    if !opt { return Err("is a directory"); }
                    let mut c = self.cwd;
                    loop { if c == x { return Err("busy"); } if c == 0 { break; } c = self.n[c].parent; }
                }
                self.remove_subtree(x);
            }
            "mv" | "cp" => {
                let src = self.res_ex(args[0])?;
                let sdir = self.n[src].dir;
                if cmd == "cp" && !opt && sdir { return Err("is a directory"); }
                let (t, nm) = match self.resolve(args[1], true)? {
                    R::Ex(d) => {
                        if self.n[d].dir { (d, self.n[src].name.clone()) } else { (self.n[d].parent, self.n[d].name.clone()) }
                    }
                    R::New(p, name, tr) => { if tr { return Err(NSF); } (p, name) }
                };
                if sdir {
                    let mut c = t;
                    loop { if c == src { return Err("into own subtree"); } if c == 0 { break; } c = self.n[c].parent; }
                }
                if let Some(&e) = self.n[t].ch.get(&nm) {
                    if e == src { return Ok(()); }
                    if self.n[e].dir || sdir { return Err("already exists"); }
                    self.remove_subtree(e);
                }
                if cmd == "mv" {
                    self.detach(src);
                    self.attach(src, t, nm);
                } else {
                    let id = self.copy(src, t, nm.clone());
                    self.n[t].ch.insert(nm, id);
                    let s = self.n[id].size;
                    self.add(t, s);
                }
            }
            "ls" => {
                let x = self.res_ex(if na == 0 { "." } else { args[0] })?;
                if self.n[x].dir {
                    for (nm, &c) in self.n[x].ch.iter() {
                        out.push_str(nm);
                        if self.n[c].dir { out.push('/'); } else { out.push(' '); out.push_str(&self.n[c].size.to_string()); }
                        out.push('\n');
                    }
                } else {
                    out.push_str(&self.n[x].name); out.push(' ');
                    out.push_str(&self.n[x].size.to_string()); out.push('\n');
                }
            }
            "du" => {
                let x = self.res_ex(if na == 0 { "." } else { args[0] })?;
                out.push_str(&self.n[x].size.to_string()); out.push('\n');
            }
            "find" => {
                let x = self.res_ex(if na == 0 { "." } else { args[0] })?;
                let mut path = self.abs(x);
                self.find(x, &mut path, out);
            }
            _ => {}
        }
        Ok(())
    }
}

fn main() {
    let mut inp = String::new();
    io::stdin().read_to_string(&mut inp).unwrap();
    let mut fs = Fs { n: vec![Node { name: String::new(), parent: 0, dir: true, size: 0, ch: BTreeMap::new() }], free: vec![], cwd: 0 };
    let mut out = String::new();
    let cmds = ["pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find"];
    for line in inp.lines() {
        let toks: Vec<&str> = line.split(|c| c == ' ' || c == '\t').filter(|t| !t.is_empty()).collect();
        if toks.is_empty() { continue; }
        let cmd = toks[0];
        if !cmds.contains(&cmd) {
            out.push_str(&format!("error: {}: unknown command\n", cmd));
            continue;
        }
        let args = toks[1..].to_vec();
        if let Err(e) = fs.exec(cmd, args, &mut out) {
            out.push_str(&format!("error: {}: {}\n", cmd, e));
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```