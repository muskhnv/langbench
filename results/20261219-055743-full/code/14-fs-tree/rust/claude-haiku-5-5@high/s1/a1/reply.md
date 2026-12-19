```rust
use std::collections::BTreeMap;
use std::fmt::Write;
use std::io::{self, Read, Write as IoWrite};

struct Node {
    parent: usize,
    name: String,
    dir: bool,
    size: u64,
    children: BTreeMap<String, usize>,
}

struct Fs {
    nodes: Vec<Node>,
    free: Vec<usize>,
    cwd: usize,
}

enum Res {
    Found(usize),
    New(usize, String, bool),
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

    fn add_child(&mut self, p: usize, name: String, dir: bool, size: u64) -> usize {
        let id = self.alloc(Node {
            parent: p,
            name: name.clone(),
            dir,
            size,
            children: BTreeMap::new(),
        });
        self.nodes[p].children.insert(name, id);
        id
    }

    fn detach(&mut self, id: usize) {
        let p = self.nodes[id].parent;
        let name = self.nodes[id].name.clone();
        self.nodes[p].children.remove(&name);
    }

    fn free_tree(&mut self, root: usize) {
        let mut st = vec![root];
        while let Some(x) = st.pop() {
            let ch: Vec<usize> = self.nodes[x].children.values().copied().collect();
            st.extend(ch);
            self.nodes[x].children.clear();
            self.nodes[x].name.clear();
            self.free.push(x);
        }
    }

    fn clone_tree(&mut self, src: usize, parent: usize, name: String) -> usize {
        let dir = self.nodes[src].dir;
        let size = self.nodes[src].size;
        let id = self.alloc(Node {
            parent,
            name,
            dir,
            size,
            children: BTreeMap::new(),
        });
        let kids: Vec<(String, usize)> = self.nodes[src]
            .children
            .iter()
            .map(|(k, v)| (k.clone(), *v))
            .collect();
        for (k, c) in kids {
            let nc = self.clone_tree(c, id, k.clone());
            self.nodes[id].children.insert(k, nc);
        }
        id
    }

    fn abs_path(&self, id: usize) -> String {
        if id == 0 {
            return "/".to_string();
        }
        let mut parts: Vec<&str> = Vec::new();
        let mut c = id;
        while c != 0 {
            parts.push(self.nodes[c].name.as_str());
            c = self.nodes[c].parent;
        }
        let mut s = String::new();
        for p in parts.iter().rev() {
            s.push('/');
            s.push_str(p);
        }
        s
    }

    fn is_anc_or_self(&self, anc: usize, x: usize) -> bool {
        let mut c = x;
        loop {
            if c == anc {
                return true;
            }
            if c == 0 {
                return false;
            }
            c = self.nodes[c].parent;
        }
    }
}

fn resolve(fs: &Fs, path: &str) -> Result<Res, &'static str> {
    let trailing = path.ends_with('/');
    let mut cur = if path.starts_with('/') { 0 } else { fs.cwd };
    let comps: Vec<&str> = path.split('/').filter(|c| !c.is_empty()).collect();
    let n = comps.len();
    for (i, &c) in comps.iter().enumerate() {
        if !fs.nodes[cur].dir {
            return Err("not a directory");
        }
        match c {
            "." => {}
            ".." => cur = fs.nodes[cur].parent,
            _ => match fs.nodes[cur].children.get(c) {
                Some(&ch) => cur = ch,
                None => {
                    if i + 1 == n {
                        return Ok(Res::New(cur, c.to_string(), trailing));
                    }
                    return Err("no such file or directory");
                }
            },
        }
    }
    if trailing && !fs.nodes[cur].dir {
        return Err("not a directory");
    }
    Ok(Res::Found(cur))
}

fn plain(fs: &Fs, p: &str) -> Result<usize, &'static str> {
    match resolve(fs, p)? {
        Res::Found(id) => Ok(id),
        Res::New(..) => Err("no such file or directory"),
    }
}

fn mkdir_p(fs: &mut Fs, path: &str) -> Result<(), &'static str> {
    let mut cur = if path.starts_with('/') { 0 } else { fs.cwd };
    for c in path.split('/').filter(|c| !c.is_empty()) {
        if !fs.nodes[cur].dir {
            return Err("not a directory");
        }
        if c == "." {
            continue;
        }
        if c == ".." {
            cur = fs.nodes[cur].parent;
            continue;
        }
        let existing = fs.nodes[cur].children.get(c).copied();
        match existing {
            Some(ch) => {
                if !fs.nodes[ch].dir {
                    return Err("not a directory");
                }
                cur = ch;
            }
            None => {
                cur = fs.add_child(cur, c.to_string(), true, 0);
            }
        }
    }
    Ok(())
}

fn valid_name(s: &str) -> bool {
    let b = s.as_bytes();
    if b.is_empty() || b.len() > 32 {
        return false;
    }
    if b[0] == b'-' {
        return false;
    }
    if s == "." || s == ".." {
        return false;
    }
    b.iter().all(|&c| {
        c.is_ascii_alphanumeric() || c == b'.' || c == b'_' || c == b'-'
    })
}

fn valid_path(p: &str) -> bool {
    p.split('/')
        .filter(|c| !c.is_empty())
        .all(|c| c == "." || c == ".." || valid_name(c))
}

fn parse_size(s: &str) -> Option<u64> {
    if s.is_empty() || s.len() > 10 {
        return None;
    }
    if !s.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let v: u64 = s.parse().ok()?;
    if v <= 1_000_000_000 {
        Some(v)
    } else {
        None
    }
}

fn transfer(fs: &mut Fs, is_mv: bool, rec: bool, a: &[&str]) -> Result<(), &'static str> {
    let s = plain(fs, a[0])?;
    if !is_mv && !rec && fs.nodes[s].dir {
        return Err("is a directory");
    }
    let (t, nm) = match resolve(fs, a[1])? {
        Res::Found(d) => {
            if fs.nodes[d].dir {
                (d, fs.nodes[s].name.clone())
            } else {
                (fs.nodes[d].parent, fs.nodes[d].name.clone())
            }
        }
        Res::New(p, n, tr) => {
            if tr {
                return Err("no such file or directory");
            }
            (p, n)
        }
    };
    if fs.nodes[s].dir && fs.is_anc_or_self(s, t) {
        return Err("into own subtree");
    }
    let existing = fs.nodes[t].children.get(&nm).copied();
    if let Some(e) = existing {
        if e == s {
            return Ok(());
        }
        if fs.nodes[e].dir || fs.nodes[s].dir {
            return Err("already exists");
        }
        fs.nodes[t].children.remove(&nm);
        fs.free_tree(e);
    }
    if is_mv {
        fs.detach(s);
        fs.nodes[s].parent = t;
        fs.nodes[s].name = nm.clone();
        fs.nodes[t].children.insert(nm, s);
    } else {
        let c = fs.clone_tree(s, t, nm.clone());
        fs.nodes[t].children.insert(nm, c);
    }
    Ok(())
}

fn run(
    fs: &mut Fs,
    cmd: &str,
    a: &[&str],
    rec: bool,
    size: u64,
    out: &mut String,
) -> Result<(), &'static str> {
    match cmd {
        "pwd" => {
            let p = fs.abs_path(fs.cwd);
            writeln!(out, "{}", p).unwrap();
        }
        "cd" => {
            let id = plain(fs, a[0])?;
            if !fs.nodes[id].dir {
                return Err("not a directory");
            }
            fs.cwd = id;
        }
        "mkdir" => {
            if rec {
                mkdir_p(fs, a[0])?;
            } else {
                match resolve(fs, a[0])? {
                    Res::Found(_) => return Err("already exists"),
                    Res::New(p, n, _) => {
                        fs.add_child(p, n, true, 0);
                    }
                }
            }
        }
        "touch" => match resolve(fs, a[0])? {
            Res::Found(id) => {
                if fs.nodes[id].dir {
                    return Err("is a directory");
                }
                fs.nodes[id].size = size;
            }
            Res::New(p, n, tr) => {
                if tr {
                    return Err("no such file or directory");
                }
                fs.add_child(p, n, false, size);
            }
        },
        "rm" => {
            let id = plain(fs, a[0])?;
            if fs.nodes[id].dir {
                if !rec {
                    return Err("is a directory");
                }
                if fs.is_anc_or_self(id, fs.cwd) {
                    return Err("busy");
                }
            }
            fs.detach(id);
            fs.free_tree(id);
        }
        "mv" => transfer(fs, true, false, a)?,
        "cp" => transfer(fs, false, rec, a)?,
        "ls" => {
            let path = if a.is_empty() { "." } else { a[0] };
            let id = plain(fs, path)?;
            let node = &fs.nodes[id];
            if node.dir {
                for (k, &c) in node.children.iter() {
                    if fs.nodes[c].dir {
                        writeln!(out, "{}/", k).unwrap();
                    } else {
                        writeln!(out, "{} {}", k, fs.nodes[c].size).unwrap();
                    }
                }
            } else {
                writeln!(out, "{} {}", node.name, node.size).unwrap();
            }
        }
        "du" => {
            let path = if a.is_empty() { "." } else { a[0] };
            let id = plain(fs, path)?;
            let mut total: u64 = 0;
            let mut st = vec![id];
            while let Some(x) = st.pop() {
                if !fs.nodes[x].dir {
                    total += fs.nodes[x].size;
                }
                for &c in fs.nodes[x].children.values() {
                    st.push(c);
                }
            }
            writeln!(out, "{}", total).unwrap();
        }
        "find" => {
            let path = if a.is_empty() { "." } else { a[0] };
            let id = plain(fs, path)?;
            let mut st = vec![id];
            while let Some(x) = st.pop() {
                let p = fs.abs_path(x);
                if fs.nodes[x].dir && x != 0 {
                    writeln!(out, "{}/", p).unwrap();
                } else {
                    writeln!(out, "{}", p).unwrap();
                }
                let kids: Vec<usize> = fs.nodes[x].children.values().copied().collect();
                for &k in kids.iter().rev() {
                    st.push(k);
                }
            }
        }
        _ => {}
    }
    Ok(())
}

fn process(fs: &mut Fs, tokens: &[&str], out: &mut String) {
    let cmd = tokens[0];
    let known = [
        "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find",
    ];
    if !known.contains(&cmd) {
        writeln!(out, "error: {}: unknown command", cmd).unwrap();
        return;
    }
    let mut a: &[&str] = &tokens[1..];
    let rec_opt = match cmd {
        "mkdir" => Some("-p"),
        "rm" | "cp" => Some("-r"),
        _ => None,
    };
    let mut rec = false;
    if let Some(o) = rec_opt {
        if a.first() == Some(&o) {
            rec = true;
            a = &a[1..];
        }
    }
    let (lo, hi) = match cmd {
        "pwd" => (0, 0),
        "cd" => (1, 1),
        "mkdir" => (1, 1),
        "touch" => (2, 2),
        "rm" => (1, 1),
        "mv" => (2, 2),
        "cp" => (2, 2),
        _ => (0, 1),
    };
    if a.len() < lo || a.len() > hi {
        writeln!(out, "error: {}: usage", cmd).unwrap();
        return;
    }
    for (i, p) in a.iter().enumerate() {
        if cmd == "touch" && i == 1 {
            continue;
        }
        if !valid_path(p) {
            writeln!(out, "error: {}: invalid path", cmd).unwrap();
            return;
        }
    }
    let mut size: u64 = 0;
    if cmd == "touch" {
        match parse_size(a[1]) {
            Some(v) => size = v,
            None => {
                writeln!(out, "error: {}: invalid size", cmd).unwrap();
                return;
            }
        }
    }
    if let Err(e) = run(fs, cmd, a, rec, size, out) {
        writeln!(out, "error: {}: {}", cmd, e).unwrap();
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut fs = Fs {
        nodes: vec![Node {
            parent: 0,
            name: String::new(),
            dir: true,
            size: 0,
            children: BTreeMap::new(),
        }],
        free: Vec::new(),
        cwd: 0,
    };
    let mut out = String::new();
    for line in input.lines() {
        let tokens: Vec<&str> = line
            .split(|c| c == ' ' || c == '\t')
            .filter(|t| !t.is_empty())
            .collect();
        if tokens.is_empty() {
            continue;
        }
        process(&mut fs, &tokens, &mut out);
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```