The program keeps every entry in one array and links entries by index, so the working directory is an entry and stays correct after `mv`. Each node stores:
- its parent index and its name;
- whether it is a directory;
- `size`: the file's own size, or for a directory the total size of all files below it;
- its children in a `BTreeMap`, so names come out in byte order.

How the commands are handled:
- **Directory totals.** Whenever a file is added, resized or removed, or a subtree is attached or detached, the change is applied to every ancestor. Depth is at most 100, so this is cheap, and `du` reads a single stored number instead of walking the subtree.
- **Path resolution.** `resolve` walks the components one by one. When asked to, it returns a *new path* (parent plus new name, and whether the path ended with `/`) instead of `no such file or directory`. Every command except `mkdir` rejects a new path that ends with `/`.
- **`busy` and `into own subtree`.** Both are found by walking up the parent chain from the working directory or from the target directory T.
- **`mv`, `cp`, `rm -r`.** `mv` detaches the subtree and re-attaches it under its new name. `cp` makes a full recursive copy. `rm -r` frees the subtree's slots so `cp` can reuse them, which keeps memory bounded.
- **Error order.** For each line the code checks, in this order: unknown command, option, argument count (`usage`), path validity and size validity left to right, then the command's own steps.
- **Output.** All output is collected in one string and printed at the end.

```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

struct Node {
    parent: usize,
    name: String,
    is_dir: bool,
    size: u64,
    children: BTreeMap<String, usize>,
}

enum R {
    Exist(usize),
    New(usize, String, bool),
}

struct Fs {
    n: Vec<Node>,
    free: Vec<usize>,
    cwd: usize,
}

fn valid_name(s: &str) -> bool {
    if s.is_empty() || s.len() > 32 || s == "." || s == ".." || s.starts_with('-') {
        return false;
    }
    s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'_' || b == b'-')
}

fn valid_path(p: &str) -> bool {
    p.split('/').filter(|s| !s.is_empty()).all(|c| c == "." || c == ".." || valid_name(c))
}

impl Fs {
    fn resolve(&self, path: &str, allow_new: bool) -> Result<R, &'static str> {
        let comps: Vec<&str> = path.split('/').filter(|s| !s.is_empty()).collect();
        let mut cur = if path.starts_with('/') { 0 } else { self.cwd };
        let trailing = path.ends_with('/');
        for (i, c) in comps.iter().enumerate() {
            if !self.n[cur].is_dir {
                return Err("not a directory");
            }
            match *c {
                "." => {}
                ".." => cur = self.n[cur].parent,
                name => match self.n[cur].children.get(name) {
                    Some(&x) => cur = x,
                    None => {
                        if allow_new && i + 1 == comps.len() {
                            return Ok(R::New(cur, name.to_string(), trailing));
                        } else {
                            return Err("no such file or directory");
                        }
                    }
                },
            }
        }
        if trailing && !self.n[cur].is_dir {
            return Err("not a directory");
        }
        Ok(R::Exist(cur))
    }
    fn chain(&mut self, mut d: usize, delta: u64, add: bool) {
        loop {
            if add {
                self.n[d].size += delta;
            } else {
                self.n[d].size -= delta;
            }
            if d == 0 {
                break;
            }
            d = self.n[d].parent;
        }
    }
    fn alloc(&mut self, name: String, is_dir: bool, size: u64, parent: usize) -> usize {
        let node = Node { parent, name, is_dir, size, children: BTreeMap::new() };
        if let Some(id) = self.free.pop() {
            self.n[id] = node;
            id
        } else {
            self.n.push(node);
            self.n.len() - 1
        }
    }
    fn attach(&mut self, id: usize, p: usize) {
        self.n[id].parent = p;
        let name = self.n[id].name.clone();
        self.n[p].children.insert(name, id);
        let s = self.n[id].size;
        self.chain(p, s, true);
    }
    fn detach(&mut self, id: usize) {
        let p = self.n[id].parent;
        let name = self.n[id].name.clone();
        self.n[p].children.remove(&name);
        let s = self.n[id].size;
        self.chain(p, s, false);
    }
    fn free_subtree(&mut self, id: usize) {
        let mut st = vec![id];
        while let Some(x) = st.pop() {
            let ch = std::mem::take(&mut self.n[x].children);
            for (_, c) in ch {
                st.push(c);
            }
            self.n[x].name = String::new();
            self.free.push(x);
        }
    }
    fn remove(&mut self, id: usize) {
        self.detach(id);
        self.free_subtree(id);
    }
    fn copy(&mut self, src: usize, name: String) -> usize {
        let is_dir = self.n[src].is_dir;
        let size = self.n[src].size;
        let id = self.alloc(name, is_dir, size, 0);
        let ch: Vec<(String, usize)> =
            self.n[src].children.iter().map(|(k, &v)| (k.clone(), v)).collect();
        for (k, c) in ch {
            let nc = self.copy(c, k.clone());
            self.n[nc].parent = id;
            self.n[id].children.insert(k, nc);
        }
        id
    }
    fn abs(&self, mut id: usize) -> String {
        if id == 0 {
            return "/".to_string();
        }
        let mut parts = vec![];
        while id != 0 {
            parts.push(self.n[id].name.as_str());
            id = self.n[id].parent;
        }
        let mut s = String::new();
        for p in parts.iter().rev() {
            s.push('/');
            s.push_str(p);
        }
        s
    }
    fn is_anc_or_self(&self, anc: usize, mut x: usize) -> bool {
        loop {
            if x == anc {
                return true;
            }
            if x == 0 {
                return false;
            }
            x = self.n[x].parent;
        }
    }
    fn find_rec(&self, id: usize, buf: &mut String, out: &mut String) {
        out.push_str(if buf.is_empty() { "/" } else { buf });
        if self.n[id].is_dir && id != 0 {
            out.push('/');
        }
        out.push('\n');
        if self.n[id].is_dir {
            for (k, &c) in self.n[id].children.iter() {
                let l = buf.len();
                buf.push('/');
                buf.push_str(k);
                self.find_rec(c, buf, out);
                buf.truncate(l);
            }
        }
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut fs = Fs {
        n: vec![Node { parent: 0, name: String::new(), is_dir: true, size: 0, children: BTreeMap::new() }],
        free: vec![],
        cwd: 0,
    };
    let mut out = String::new();
    for line in input.lines() {
        let line = line.trim_end_matches('\r');
        let toks: Vec<&str> = line.split(|c| c == ' ' || c == '\t').filter(|s| !s.is_empty()).collect();
        if toks.is_empty() {
            continue;
        }
        let cmd = toks[0];
        let mut args: &[&str] = &toks[1..];
        let known = ["pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find"];
        if !known.contains(&cmd) {
            out.push_str(&format!("error: {}: unknown command\n", cmd));
            continue;
        }
        let mut opt = false;
        let optname = match cmd {
            "mkdir" => Some("-p"),
            "rm" | "cp" => Some("-r"),
            _ => None,
        };
        if let Some(o) = optname {
            if args.first() == Some(&o) {
                opt = true;
                args = &args[1..];
            }
        }
        let ok_count = match cmd {
            "pwd" => args.len() == 0,
            "cd" | "mkdir" | "rm" => args.len() == 1,
            "touch" | "mv" | "cp" => args.len() == 2,
            _ => args.len() <= 1,
        };
        let res: Result<(), &'static str> = (|| {
            if !ok_count {
                return Err("usage");
            }
            // validate
            for (i, a) in args.iter().enumerate() {
                if cmd == "touch" && i == 1 {
                    let ok = a.len() >= 1
                        && a.len() <= 10
                        && a.bytes().all(|b| b.is_ascii_digit())
                        && a.parse::<u64>().unwrap() <= 1_000_000_000;
                    if !ok {
                        return Err("invalid size");
                    }
                } else if !valid_path(a) {
                    return Err("invalid path");
                }
            }
            match cmd {
                "pwd" => {
                    out.push_str(&fs.abs(fs.cwd));
                    out.push('\n');
                }
                "cd" => {
                    if let R::Exist(x) = fs.resolve(args[0], false)? {
                        if !fs.n[x].is_dir {
                            return Err("not a directory");
                        }
                        fs.cwd = x;
                    }
                }
                "mkdir" => {
                    let path = args[0];
                    if opt {
                        let mut cur = if path.starts_with('/') { 0 } else { fs.cwd };
                        for c in path.split('/').filter(|s| !s.is_empty()) {
                            match c {
                                "." => {}
                                ".." => cur = fs.n[cur].parent,
                                name => match fs.n[cur].children.get(name) {
                                    Some(&x) => {
                                        if !fs.n[x].is_dir {
                                            return Err("not a directory");
                                        }
                                        cur = x;
                                    }
                                    None => {
                                        let id = fs.alloc(name.to_string(), true, 0, cur);
                                        fs.attach(id, cur);
                                        cur = id;
                                    }
                                },
                            }
                        }
                    } else {
                        match fs.resolve(path, true)? {
                            R::Exist(_) => return Err("already exists"),
                            R::New(p, name, _) => {
                                let id = fs.alloc(name, true, 0, p);
                                fs.attach(id, p);
                            }
                        }
                    }
                }
                "touch" => {
                    let size: u64 = args[1].parse().unwrap();
                    match fs.resolve(args[0], true)? {
                        R::Exist(x) => {
                            if fs.n[x].is_dir {
                                return Err("is a directory");
                            }
                            let old = fs.n[x].size;
                            if size >= old {
                                fs.chain(x, size - old, true);
                            } else {
                                fs.chain(x, old - size, false);
                            }
                        }
                        R::New(p, name, tr) => {
                            if tr {
                                return Err("no such file or directory");
                            }
                            let id = fs.alloc(name, false, size, p);
                            fs.attach(id, p);
                        }
                    }
                }
                "rm" => {
                    if let R::Exist(x) = fs.resolve(args[0], false)? {
                        if fs.n[x].is_dir {
                            if !opt {
                                return Err("is a directory");
                            }
                            if fs.is_anc_or_self(x, fs.cwd) {
                                return Err("busy");
                            }
                        }
                        fs.remove(x);
                    }
                }
                "mv" | "cp" => {
                    let src = match fs.resolve(args[0], false)? {
                        R::Exist(x) => x,
                        _ => unreachable!(),
                    };
                    if cmd == "cp" && !opt && fs.n[src].is_dir {
                        return Err("is a directory");
                    }
                    let (t, nname) = match fs.resolve(args[1], true)? {
                        R::Exist(d) => {
                            if fs.n[d].is_dir {
                                (d, fs.n[src].name.clone())
                            } else {
                                (fs.n[d].parent, fs.n[d].name.clone())
                            }
                        }
                        R::New(p, name, tr) => {
                            if tr {
                                return Err("no such file or directory");
                            }
                            (p, name)
                        }
                    };
                    if fs.n[src].is_dir && fs.is_anc_or_self(src, t) {
                        return Err("into own subtree");
                    }
                    if let Some(&e) = fs.n[t].children.get(&nname) {
                        if e == src {
                            return Ok(());
                        }
                        if fs.n[e].is_dir || fs.n[src].is_dir {
                            return Err("already exists");
                        }
                        fs.remove(e);
                    }
                    if cmd == "mv" {
                        fs.detach(src);
                        fs.n[src].name = nname;
                        fs.attach(src, t);
                    } else {
                        let id = fs.copy(src, nname);
                        fs.attach(id, t);
                    }
                }
                "ls" | "du" | "find" => {
                    let p = if args.is_empty() { "." } else { args[0] };
                    let x = match fs.resolve(p, false)? {
                        R::Exist(x) => x,
                        _ => unreachable!(),
                    };
                    match cmd {
                        "ls" => {
                            if fs.n[x].is_dir {
                                for (k, &c) in fs.n[x].children.iter() {
                                    if fs.n[c].is_dir {
                                        out.push_str(k);
                                        out.push_str("/\n");
                                    } else {
                                        out.push_str(&format!("{} {}\n", k, fs.n[c].size));
                                    }
                                }
                            } else {
                                out.push_str(&format!("{} {}\n", fs.n[x].name, fs.n[x].size));
                            }
                        }
                        "du" => {
                            out.push_str(&format!("{}\n", fs.n[x].size));
                        }
                        _ => {
                            let mut buf = if x == 0 { String::new() } else { fs.abs(x) };
                            fs.find_rec(x, &mut buf, &mut out);
                        }
                    }
                }
                _ => {}
            }
            Ok(())
        })();
        if let Err(e) = res {
            out.push_str(&format!("error: {}: {}\n", cmd, e));
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```