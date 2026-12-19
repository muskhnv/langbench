```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

const ROOT: usize = 0;
const NSF: &str = "no such file or directory";

struct Node {
    name: Vec<u8>,
    parent: usize,
    is_dir: bool,
    size: u64,
    children: BTreeMap<Vec<u8>, usize>,
}

enum R {
    Found(usize),
    New { parent: usize, name: Vec<u8>, trailing: bool },
}

struct Fs {
    nodes: Vec<Node>,
    free: Vec<usize>,
    cwd: usize,
}

fn valid_name(s: &[u8]) -> bool {
    if s.is_empty() || s.len() > 32 {
        return false;
    }
    if s[0] == b'-' {
        return false;
    }
    s.iter().all(|&c| c.is_ascii_alphanumeric() || c == b'.' || c == b'_' || c == b'-')
}

fn valid_path(p: &str) -> bool {
    p.split('/')
        .filter(|c| !c.is_empty())
        .all(|c| c == "." || c == ".." || valid_name(c.as_bytes()))
}

fn parse_size(s: &str) -> Option<u64> {
    let b = s.as_bytes();
    if b.is_empty() || b.len() > 10 || !b.iter().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let v: u64 = s.parse().ok()?;
    if v <= 1_000_000_000 { Some(v) } else { None }
}

impl Fs {
    fn alloc(&mut self, n: Node) -> usize {
        if let Some(i) = self.free.pop() {
            self.nodes[i] = n;
            i
        } else {
            self.nodes.push(n);
            self.nodes.len() - 1
        }
    }

    fn is_anc(&self, a: usize, x: usize) -> bool {
        let mut x = x;
        loop {
            if x == a {
                return true;
            }
            if x == ROOT {
                return false;
            }
            x = self.nodes[x].parent;
        }
    }

    fn abs_path(&self, id: usize) -> String {
        if id == ROOT {
            return "/".to_string();
        }
        let mut parts: Vec<String> = Vec::new();
        let mut x = id;
        while x != ROOT {
            parts.push(String::from_utf8_lossy(&self.nodes[x].name).into_owned());
            x = self.nodes[x].parent;
        }
        let mut s = String::new();
        for p in parts.iter().rev() {
            s.push('/');
            s.push_str(p);
        }
        s
    }

    fn resolve(&self, path: &str, allow_new: bool) -> Result<R, &'static str> {
        let mut cur = if path.starts_with('/') { ROOT } else { self.cwd };
        let comps: Vec<&str> = path.split('/').filter(|c| !c.is_empty()).collect();
        let trailing = path.ends_with('/');
        for (i, c) in comps.iter().enumerate() {
            if !self.nodes[cur].is_dir {
                return Err("not a directory");
            }
            match *c {
                "." => {}
                ".." => cur = self.nodes[cur].parent,
                name => {
                    match self.nodes[cur].children.get(name.as_bytes()) {
                        Some(&ch) => cur = ch,
                        None => {
                            if allow_new && i == comps.len() - 1 {
                                return Ok(R::New {
                                    parent: cur,
                                    name: name.as_bytes().to_vec(),
                                    trailing,
                                });
                            }
                            return Err(NSF);
                        }
                    }
                }
            }
        }
        if trailing && !self.nodes[cur].is_dir {
            return Err("not a directory");
        }
        Ok(R::Found(cur))
    }

    fn found(&self, p: &str) -> Result<usize, &'static str> {
        match self.resolve(p, false)? {
            R::Found(id) => Ok(id),
            _ => Err(NSF),
        }
    }

    fn free_subtree(&mut self, id: usize) {
        let mut st = vec![id];
        while let Some(x) = st.pop() {
            let ch = std::mem::take(&mut self.nodes[x].children);
            for (_, c) in ch {
                st.push(c);
            }
            self.free.push(x);
        }
    }

    fn remove_entry(&mut self, id: usize) {
        let p = self.nodes[id].parent;
        let name = self.nodes[id].name.clone();
        self.nodes[p].children.remove(&name);
        self.free_subtree(id);
    }

    fn copy_tree(&mut self, src: usize, parent: usize, name: Vec<u8>) -> usize {
        let is_dir = self.nodes[src].is_dir;
        let size = self.nodes[src].size;
        let id = self.alloc(Node {
            name,
            parent,
            is_dir,
            size,
            children: BTreeMap::new(),
        });
        if is_dir {
            let kids: Vec<(Vec<u8>, usize)> = self.nodes[src]
                .children
                .iter()
                .map(|(k, &v)| (k.clone(), v))
                .collect();
            for (k, c) in kids {
                let nc = self.copy_tree(c, id, k.clone());
                self.nodes[id].children.insert(k, nc);
            }
        }
        id
    }

    fn mkdir_p(&mut self, p: &str) -> Result<(), &'static str> {
        let mut cur = if p.starts_with('/') { ROOT } else { self.cwd };
        for c in p.split('/').filter(|c| !c.is_empty()) {
            if !self.nodes[cur].is_dir {
                return Err("not a directory");
            }
            match c {
                "." => {}
                ".." => cur = self.nodes[cur].parent,
                name => {
                    let key = name.as_bytes().to_vec();
                    let found = self.nodes[cur].children.get(&key).copied();
                    match found {
                        Some(ch) => cur = ch,
                        None => {
                            let id = self.alloc(Node {
                                name: key.clone(),
                                parent: cur,
                                is_dir: true,
                                size: 0,
                                children: BTreeMap::new(),
                            });
                            self.nodes[cur].children.insert(key, id);
                            cur = id;
                        }
                    }
                }
            }
        }
        if !self.nodes[cur].is_dir {
            return Err("not a directory");
        }
        Ok(())
    }

    fn transfer(&mut self, is_mv: bool, rec: bool, sp: &str, dp: &str) -> Result<(), &'static str> {
        let s = self.found(sp)?;
        if !is_mv && !rec && self.nodes[s].is_dir {
            return Err("is a directory");
        }
        let (t, n) = match self.resolve(dp, true)? {
            R::Found(id) => {
                if self.nodes[id].is_dir {
                    (id, self.nodes[s].name.clone())
                } else {
                    (self.nodes[id].parent, self.nodes[id].name.clone())
                }
            }
            R::New { parent, name, trailing } => {
                if trailing {
                    return Err(NSF);
                }
                (parent, name)
            }
        };
        if self.nodes[s].is_dir && self.is_anc(s, t) {
            return Err("into own subtree");
        }
        let existing = self.nodes[t].children.get(&n).copied();
        if let Some(e) = existing {
            if e == s {
                return Ok(());
            }
            if self.nodes[e].is_dir || self.nodes[s].is_dir {
                return Err("already exists");
            }
            self.nodes[t].children.remove(&n);
            self.free_subtree(e);
        }
        if is_mv {
            let sp_ = self.nodes[s].parent;
            let sname = self.nodes[s].name.clone();
            self.nodes[sp_].children.remove(&sname);
            self.nodes[s].parent = t;
            self.nodes[s].name = n.clone();
            self.nodes[t].children.insert(n, s);
        } else {
            let c = self.copy_tree(s, t, n.clone());
            self.nodes[t].children.insert(n, c);
        }
        Ok(())
    }

    fn exec(&mut self, cmd: &str, opt: bool, args: &[&str], out: &mut String) -> Result<(), &'static str> {
        match cmd {
            "pwd" => {
                let p = self.abs_path(self.cwd);
                out.push_str(&p);
                out.push('\n');
                Ok(())
            }
            "cd" => {
                let id = self.found(args[0])?;
                if !self.nodes[id].is_dir {
                    return Err("not a directory");
                }
                self.cwd = id;
                Ok(())
            }
            "mkdir" => {
                let p = args[0];
                if opt {
                    return self.mkdir_p(p);
                }
                match self.resolve(p, true)? {
                    R::Found(_) => Err("already exists"),
                    R::New { parent, name, .. } => {
                        let id = self.alloc(Node {
                            name: name.clone(),
                            parent,
                            is_dir: true,
                            size: 0,
                            children: BTreeMap::new(),
                        });
                        self.nodes[parent].children.insert(name, id);
                        Ok(())
                    }
                }
            }
            "touch" => {
                let size = parse_size(args[1]).unwrap();
                match self.resolve(args[0], true)? {
                    R::Found(id) => {
                        if self.nodes[id].is_dir {
                            Err("is a directory")
                        } else {
                            self.nodes[id].size = size;
                            Ok(())
                        }
                    }
                    R::New { parent, name, trailing } => {
                        if trailing {
                            return Err(NSF);
                        }
                        let id = self.alloc(Node {
                            name: name.clone(),
                            parent,
                            is_dir: false,
                            size,
                            children: BTreeMap::new(),
                        });
                        self.nodes[parent].children.insert(name, id);
                        Ok(())
                    }
                }
            }
            "rm" => {
                let id = self.found(args[0])?;
                if self.nodes[id].is_dir {
                    if !opt {
                        return Err("is a directory");
                    }
                    if self.is_anc(id, self.cwd) {
                        return Err("busy");
                    }
                }
                self.remove_entry(id);
                Ok(())
            }
            "mv" => self.transfer(true, false, args[0], args[1]),
            "cp" => self.transfer(false, opt, args[0], args[1]),
            "ls" => {
                let p = args.get(0).copied().unwrap_or(".");
                let id = self.found(p)?;
                if self.nodes[id].is_dir {
                    for (k, &c) in self.nodes[id].children.iter() {
                        let name = String::from_utf8_lossy(k);
                        if self.nodes[c].is_dir {
                            out.push_str(&format!("{}/\n", name));
                        } else {
                            out.push_str(&format!("{} {}\n", name, self.nodes[c].size));
                        }
                    }
                } else {
                    let name = String::from_utf8_lossy(&self.nodes[id].name).into_owned();
                    out.push_str(&format!("{} {}\n", name, self.nodes[id].size));
                }
                Ok(())
            }
            "du" => {
                let p = args.get(0).copied().unwrap_or(".");
                let id = self.found(p)?;
                let mut total: u64 = 0;
                let mut st = vec![id];
                while let Some(x) = st.pop() {
                    let nd = &self.nodes[x];
                    if nd.is_dir {
                        for (_, &c) in nd.children.iter() {
                            st.push(c);
                        }
                    } else {
                        total += nd.size;
                    }
                }
                out.push_str(&format!("{}\n", total));
                Ok(())
            }
            "find" => {
                let p = args.get(0).copied().unwrap_or(".");
                let id = self.found(p)?;
                let mut st = vec![id];
                while let Some(x) = st.pop() {
                    let mut line = self.abs_path(x);
                    if self.nodes[x].is_dir && x != ROOT {
                        line.push('/');
                    }
                    out.push_str(&line);
                    out.push('\n');
                    for (_, &c) in self.nodes[x].children.iter().rev() {
                        st.push(c);
                    }
                }
                Ok(())
            }
            _ => Err("unknown command"),
        }
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();

    let mut fs = Fs {
        nodes: vec![Node {
            name: Vec::new(),
            parent: ROOT,
            is_dir: true,
            size: 0,
            children: BTreeMap::new(),
        }],
        free: Vec::new(),
        cwd: ROOT,
    };
    let mut out = String::new();

    for line in input.split('\n') {
        let toks: Vec<&str> = line
            .split(|c: char| c == ' ' || c == '\t' || c == '\r')
            .filter(|t| !t.is_empty())
            .collect();
        if toks.is_empty() {
            continue;
        }
        let cmd = toks[0];
        let known = matches!(
            cmd,
            "mkdir" | "touch" | "rm" | "mv" | "cp" | "cd" | "pwd" | "ls" | "du" | "find"
        );
        if !known {
            out.push_str(&format!("error: {}: unknown command\n", cmd));
            continue;
        }
        let mut args: &[&str] = &toks[1..];
        let mut opt = false;
        let oname = match cmd {
            "mkdir" => "-p",
            "rm" | "cp" => "-r",
            _ => "",
        };
        if !oname.is_empty() && !args.is_empty() && args[0] == oname {
            opt = true;
            args = &args[1..];
        }
        let (mn, mx) = match cmd {
            "pwd" => (0, 0),
            "cd" => (1, 1),
            "mkdir" => (1, 1),
            "touch" => (2, 2),
            "rm" => (1, 1),
            "mv" | "cp" => (2, 2),
            _ => (0, 1), // ls, du, find
        };
        if args.len() < mn || args.len() > mx {
            out.push_str(&format!("error: {}: usage\n", cmd));
            continue;
        }
        let mut bad: Option<&str> = None;
        for (i, a) in args.iter().enumerate() {
            if cmd == "touch" && i == 1 {
                if parse_size(a).is_none() {
                    bad = Some("invalid size");
                    break;
                }
            } else if !valid_path(a) {
                bad = Some("invalid path");
                break;
            }
        }
        if let Some(e) = bad {
            out.push_str(&format!("error: {}: {}\n", cmd, e));
            continue;
        }
        if let Err(e) = fs.exec(cmd, opt, args, &mut out) {
            out.push_str(&format!("error: {}: {}\n", cmd, e));
        }
    }

    let stdout = io::stdout();
    let mut h = stdout.lock();
    h.write_all(out.as_bytes()).unwrap();
    h.flush().unwrap();
}
```