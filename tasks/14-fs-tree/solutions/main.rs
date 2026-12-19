use std::fmt::Write as _;
use std::io::{self, Read, Write};

/// A failure reason, printed as `error: CMD: REASON`.
type Res<T> = Result<T, &'static str>;

const NOT_DIR: &str = "not a directory";
const NO_ENT: &str = "no such file or directory";
const EXISTS: &str = "already exists";
const IS_DIR: &str = "is a directory";

const MAX_SIZE: u64 = 1_000_000_000;
const ROOT: usize = 0;

/// Entries live in an arena and refer to each other by index; slots of removed
/// entries are recycled. Names borrow from the input text, which outlives the tree.
struct Node<'a> {
    name: &'a str,
    parent: usize, // the root is its own parent
    is_dir: bool,
    size: u64,            // file: its size; directory: total size of all files below it
    children: Vec<usize>, // directories only, sorted by name
}

impl<'a> Node<'a> {
    fn new(name: &'a str, parent: usize, is_dir: bool, size: u64) -> Self {
        Node {
            name,
            parent,
            is_dir,
            size,
            children: Vec::new(),
        }
    }
}

/// Result of walking a path: an existing entry, or a missing last name in a directory.
enum Walk<'a> {
    Found(usize),
    New(usize, &'a str),
}

struct Fs<'a> {
    nodes: Vec<Node<'a>>,
    free: Vec<usize>,
    cwd: usize,
}

fn is_name(s: &str) -> bool {
    (1..=32).contains(&s.len())
        && !s.starts_with('-')
        && s != "."
        && s != ".."
        && s.bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'.' | b'_' | b'-'))
}

fn valid_path(p: &str) -> bool {
    p.split('/')
        .all(|c| matches!(c, "" | "." | "..") || is_name(c))
}

fn components(p: &str) -> impl Iterator<Item = &str> {
    p.split('/').filter(|c| !c.is_empty())
}

fn parse_size(s: &str) -> Option<u64> {
    if !(1..=10).contains(&s.len()) || !s.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    s.parse().ok().filter(|&v| v <= MAX_SIZE)
}

impl<'a> Fs<'a> {
    fn new() -> Self {
        Fs {
            nodes: vec![Node::new("", ROOT, true, 0)],
            free: Vec::new(),
            cwd: ROOT,
        }
    }

    fn alloc(&mut self, node: Node<'a>) -> usize {
        match self.free.pop() {
            Some(id) => {
                self.nodes[id] = node;
                id
            }
            None => {
                self.nodes.push(node);
                self.nodes.len() - 1
            }
        }
    }

    /// Position of `name` among the children of `dir`: Ok if present, Err(insertion point) if not.
    fn child_pos(&self, dir: usize, name: &str) -> Result<usize, usize> {
        self.nodes[dir]
            .children
            .binary_search_by(|&c| self.nodes[c].name.cmp(name))
    }

    fn child(&self, dir: usize, name: &str) -> Option<usize> {
        self.child_pos(dir, name)
            .ok()
            .map(|i| self.nodes[dir].children[i])
    }

    /// Adds `delta` to the totals of `dir` and all its ancestors.
    fn add_size(&mut self, mut dir: usize, delta: i64) {
        loop {
            self.nodes[dir].size = self.nodes[dir].size.checked_add_signed(delta).unwrap();
            if dir == ROOT {
                break;
            }
            dir = self.nodes[dir].parent;
        }
    }

    /// Makes `id` a child of `dir`, which must not yet have a child of that name.
    fn attach(&mut self, dir: usize, id: usize) {
        let pos = self.child_pos(dir, self.nodes[id].name).unwrap_err();
        self.nodes[dir].children.insert(pos, id);
        self.nodes[id].parent = dir;
        self.add_size(dir, self.nodes[id].size as i64);
    }

    /// Takes `id` (not the root) out of its parent; the subtree stays intact.
    fn detach(&mut self, id: usize) {
        let dir = self.nodes[id].parent;
        let pos = self.child_pos(dir, self.nodes[id].name).unwrap();
        self.nodes[dir].children.remove(pos);
        self.add_size(dir, -(self.nodes[id].size as i64));
    }

    /// Detaches `id` and recycles the slots of its whole subtree.
    fn remove(&mut self, id: usize) {
        self.detach(id);
        let mut stack = vec![id];
        while let Some(n) = stack.pop() {
            stack.append(&mut self.nodes[n].children);
            self.nodes[n].children = Vec::new();
            self.free.push(n);
        }
    }

    /// Deep copy of `src` named `name`, not yet attached anywhere.
    fn clone_tree(&mut self, src: usize, name: &'a str) -> usize {
        let (is_dir, size, count) = {
            let s = &self.nodes[src];
            (s.is_dir, s.size, s.children.len())
        };
        let id = self.alloc(Node::new(name, ROOT, is_dir, size));
        self.nodes[id].children.reserve_exact(count);
        for i in 0..count {
            let c = self.nodes[src].children[i];
            let copy = self.clone_tree(c, self.nodes[c].name);
            self.nodes[copy].parent = id;
            self.nodes[id].children.push(copy);
        }
        id
    }

    /// True if `n` is `top` or a descendant of it.
    fn inside(&self, top: usize, mut n: usize) -> bool {
        loop {
            if n == top {
                return true;
            }
            if n == ROOT {
                return false;
            }
            n = self.nodes[n].parent;
        }
    }

    fn start(&self, p: &str) -> usize {
        if p.starts_with('/') { ROOT } else { self.cwd }
    }

    fn walk(&self, p: &'a str) -> Res<Walk<'a>> {
        let mut cur = self.start(p);
        let mut comps = components(p).peekable();
        while let Some(c) = comps.next() {
            if !self.nodes[cur].is_dir {
                return Err(NOT_DIR);
            }
            match c {
                "." => {}
                ".." => cur = self.nodes[cur].parent,
                _ => match self.child(cur, c) {
                    Some(child) => cur = child,
                    None if comps.peek().is_none() => return Ok(Walk::New(cur, c)),
                    None => return Err(NO_ENT),
                },
            }
        }
        if p.ends_with('/') && !self.nodes[cur].is_dir {
            return Err(NOT_DIR);
        }
        Ok(Walk::Found(cur))
    }

    /// Resolves `p` to an existing entry.
    fn lookup(&self, p: &'a str) -> Res<usize> {
        match self.walk(p)? {
            Walk::Found(n) => Ok(n),
            Walk::New(..) => Err(NO_ENT),
        }
    }

    /// Resolves `p`, also accepting a new path (ending in `/` only if `slash_ok`).
    fn lookup_new(&self, p: &'a str, slash_ok: bool) -> Res<Walk<'a>> {
        let w = self.walk(p)?;
        if matches!(w, Walk::New(..)) && p.ends_with('/') && !slash_ok {
            return Err(NO_ENT);
        }
        Ok(w)
    }

    /// Absolute path without a trailing `/` (empty for the root).
    fn path_of(&self, mut n: usize, out: &mut String) {
        let mut names = Vec::new();
        while n != ROOT {
            names.push(self.nodes[n].name);
            n = self.nodes[n].parent;
        }
        for name in names.iter().rev() {
            out.push('/');
            out.push_str(name);
        }
    }

    fn mkdir_p(&mut self, p: &'a str) -> Res<()> {
        let mut cur = self.start(p);
        for c in components(p) {
            match c {
                "." => {}
                ".." => cur = self.nodes[cur].parent,
                _ => match self.child(cur, c) {
                    Some(child) if !self.nodes[child].is_dir => return Err(NOT_DIR),
                    Some(child) => cur = child,
                    None => {
                        let dir = self.alloc(Node::new(c, cur, true, 0));
                        self.attach(cur, dir);
                        cur = dir;
                    }
                },
            }
        }
        Ok(())
    }

    /// `mv` (copy == false) and `cp`.
    fn transfer(
        &mut self,
        src_path: &'a str,
        dst_path: &'a str,
        copy: bool,
        recursive: bool,
    ) -> Res<()> {
        let src = self.lookup(src_path)?;
        let src_is_dir = self.nodes[src].is_dir;
        if copy && !recursive && src_is_dir {
            return Err(IS_DIR);
        }
        let (tdir, tname) = match self.lookup_new(dst_path, false)? {
            Walk::New(dir, name) => (dir, name),
            Walk::Found(d) if self.nodes[d].is_dir => (d, self.nodes[src].name),
            Walk::Found(f) => (self.nodes[f].parent, self.nodes[f].name),
        };
        if src_is_dir && self.inside(src, tdir) {
            return Err("into own subtree");
        }
        if let Some(old) = self.child(tdir, tname) {
            if old == src {
                return Ok(());
            }
            if src_is_dir || self.nodes[old].is_dir {
                return Err(EXISTS);
            }
            self.remove(old);
        }
        let moved = if copy {
            self.clone_tree(src, tname)
        } else {
            self.detach(src);
            self.nodes[src].name = tname;
            src
        };
        self.attach(tdir, moved);
        Ok(())
    }

    fn print_entry(&self, n: usize, out: &mut String) {
        let node = &self.nodes[n];
        if node.is_dir {
            let _ = writeln!(out, "{}/", node.name);
        } else {
            let _ = writeln!(out, "{} {}", node.name, node.size);
        }
    }

    /// Preorder listing; `path` holds the absolute path of `n` without a trailing `/`.
    fn find(&self, n: usize, path: &mut String, out: &mut String) {
        let node = &self.nodes[n];
        out.push_str(path);
        if node.is_dir {
            out.push('/');
        }
        out.push('\n');
        let len = path.len();
        for &c in &node.children {
            path.push('/');
            path.push_str(self.nodes[c].name);
            self.find(c, path, out);
            path.truncate(len);
        }
    }

    fn run(&mut self, cmd: &str, mut args: &[&'a str], out: &mut String) -> Res<()> {
        let (option, counts): (Option<&str>, &[usize]) = match cmd {
            "pwd" => (None, &[0]),
            "cd" => (None, &[1]),
            "mkdir" => (Some("-p"), &[1]),
            "touch" | "mv" => (None, &[2]),
            "rm" => (Some("-r"), &[1]),
            "cp" => (Some("-r"), &[2]),
            "ls" | "du" | "find" => (None, &[0, 1]),
            _ => return Err("unknown command"),
        };
        let mut opt = false;
        if let (Some(o), Some(&first)) = (option, args.first()) {
            if o == first {
                opt = true;
                args = &args[1..];
            }
        }
        if !counts.contains(&args.len()) {
            return Err("usage");
        }
        let mut size = 0;
        for (i, a) in args.iter().enumerate() {
            if cmd == "touch" && i == 1 {
                size = parse_size(a).ok_or("invalid size")?;
            } else if !valid_path(a) {
                return Err("invalid path");
            }
        }
        let p = args.first().copied().unwrap_or(".");

        match cmd {
            "pwd" => {
                if self.cwd == ROOT {
                    out.push('/');
                }
                self.path_of(self.cwd, out);
                out.push('\n');
            }
            "cd" => {
                let n = self.lookup(p)?;
                if !self.nodes[n].is_dir {
                    return Err(NOT_DIR);
                }
                self.cwd = n;
            }
            "mkdir" if opt => self.mkdir_p(p)?,
            "mkdir" => match self.lookup_new(p, true)? {
                Walk::Found(_) => return Err(EXISTS),
                Walk::New(dir, name) => {
                    let id = self.alloc(Node::new(name, dir, true, 0));
                    self.attach(dir, id);
                }
            },
            "touch" => match self.lookup_new(p, false)? {
                Walk::New(dir, name) => {
                    let id = self.alloc(Node::new(name, dir, false, size));
                    self.attach(dir, id);
                }
                Walk::Found(n) if self.nodes[n].is_dir => return Err(IS_DIR),
                Walk::Found(n) => {
                    let delta = size as i64 - self.nodes[n].size as i64;
                    self.nodes[n].size = size;
                    self.add_size(self.nodes[n].parent, delta);
                }
            },
            "rm" => {
                let n = self.lookup(p)?;
                if self.nodes[n].is_dir {
                    if !opt {
                        return Err(IS_DIR);
                    }
                    if self.inside(n, self.cwd) {
                        return Err("busy");
                    }
                }
                self.remove(n);
            }
            "mv" | "cp" => self.transfer(args[0], args[1], cmd == "cp", opt)?,
            "ls" => {
                let n = self.lookup(p)?;
                if self.nodes[n].is_dir {
                    for &c in &self.nodes[n].children {
                        self.print_entry(c, out);
                    }
                } else {
                    self.print_entry(n, out);
                }
            }
            "du" => {
                let n = self.lookup(p)?;
                let _ = writeln!(out, "{}", self.nodes[n].size);
            }
            "find" => {
                let n = self.lookup(p)?;
                let mut path = String::new();
                self.path_of(n, &mut path);
                self.find(n, &mut path, out);
            }
            _ => unreachable!(),
        }
        Ok(())
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();

    let mut fs = Fs::new();
    let mut out = String::new();
    for line in input.split('\n') {
        let tokens: Vec<&str> = line.split([' ', '\t']).filter(|t| !t.is_empty()).collect();
        let Some((&cmd, args)) = tokens.split_first() else {
            continue;
        };
        if let Err(reason) = fs.run(cmd, args, &mut out) {
            let _ = writeln!(out, "error: {cmd}: {reason}");
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
