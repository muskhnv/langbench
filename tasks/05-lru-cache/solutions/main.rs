use std::collections::HashMap;
use std::fmt::Write as _;
use std::io::{self, Read, Write};

const NIL: usize = usize::MAX;

struct Node {
    key: i64,
    val: i64,
    prev: usize,
    next: usize,
}

/// LRU cache as an index-linked doubly linked list stored in a Vec.
/// Indices instead of pointers keep the borrow checker happy without
/// `Rc<RefCell<..>>` or unsafe; evicted slots are reused, so the Vec never
/// grows beyond the capacity.
struct Lru {
    cap: usize,
    nodes: Vec<Node>,
    index: HashMap<i64, usize>,
    head: usize, // most recently used
    tail: usize, // least recently used
}

impl Lru {
    fn new(cap: usize) -> Self {
        Lru {
            cap,
            nodes: Vec::with_capacity(cap),
            index: HashMap::with_capacity(cap),
            head: NIL,
            tail: NIL,
        }
    }

    fn unlink(&mut self, i: usize) {
        let (prev, next) = (self.nodes[i].prev, self.nodes[i].next);
        match prev {
            NIL => self.head = next,
            p => self.nodes[p].next = next,
        }
        match next {
            NIL => self.tail = prev,
            n => self.nodes[n].prev = prev,
        }
    }

    fn push_front(&mut self, i: usize) {
        self.nodes[i].prev = NIL;
        self.nodes[i].next = self.head;
        match self.head {
            NIL => self.tail = i,
            h => self.nodes[h].prev = i,
        }
        self.head = i;
    }

    fn touch(&mut self, i: usize) {
        if self.head != i {
            self.unlink(i);
            self.push_front(i);
        }
    }

    fn get(&mut self, key: i64) -> Option<i64> {
        let i = *self.index.get(&key)?;
        self.touch(i);
        Some(self.nodes[i].val)
    }

    /// Returns the evicted key, if any.
    fn put(&mut self, key: i64, val: i64) -> Option<i64> {
        if let Some(&i) = self.index.get(&key) {
            self.nodes[i].val = val;
            self.touch(i);
            return None;
        }
        let mut evicted = None;
        let slot = if self.nodes.len() < self.cap {
            self.nodes.push(Node { key, val, prev: NIL, next: NIL });
            self.nodes.len() - 1
        } else {
            let t = self.tail;
            self.unlink(t);
            let old = self.nodes[t].key;
            self.index.remove(&old);
            evicted = Some(old);
            self.nodes[t].key = key;
            self.nodes[t].val = val;
            t
        };
        self.index.insert(key, slot);
        self.push_front(slot);
        evicted
    }

    fn keys_mru_first(&self) -> impl Iterator<Item = i64> + '_ {
        let mut cur = self.head;
        std::iter::from_fn(move || {
            (cur != NIL).then(|| {
                let node = &self.nodes[cur];
                cur = node.next;
                node.key
            })
        })
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut tokens = input.split_ascii_whitespace();
    let cap: usize = tokens.next().unwrap().parse().unwrap();
    let q: usize = tokens.next().unwrap().parse().unwrap();

    let mut cache = Lru::new(cap);
    let mut out = String::new();
    for _ in 0..q {
        let op = tokens.next().unwrap();
        let key: i64 = tokens.next().unwrap().parse().unwrap();
        if op == "PUT" {
            let val: i64 = tokens.next().unwrap().parse().unwrap();
            if let Some(old) = cache.put(key, val) {
                writeln!(out, "EVICT {old}").unwrap();
            }
        } else {
            match cache.get(key) {
                Some(v) => writeln!(out, "{v}").unwrap(),
                None => out.push_str("NONE\n"),
            }
        }
    }
    out.push_str("STATE");
    for k in cache.keys_mru_first() {
        write!(out, " {k}").unwrap();
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
