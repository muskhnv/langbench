use std::collections::HashMap;
use std::fmt::Write as FmtWrite;
use std::io::{self, Read, Write};

const NIL: usize = usize::MAX;

#[derive(Clone, Copy)]
struct Node {
    key: i64,
    val: i64,
    prev: usize,
    next: usize,
}

struct Lru {
    nodes: Vec<Node>,
    head: usize,
    tail: usize,
    map: HashMap<i64, usize>,
    cap: usize,
}

impl Lru {
    fn new(cap: usize) -> Self {
        Lru {
            nodes: Vec::new(),
            head: NIL,
            tail: NIL,
            map: HashMap::new(),
            cap,
        }
    }

    fn detach(&mut self, i: usize) {
        let p = self.nodes[i].prev;
        let n = self.nodes[i].next;
        if p != NIL {
            self.nodes[p].next = n;
        } else {
            self.head = n;
        }
        if n != NIL {
            self.nodes[n].prev = p;
        } else {
            self.tail = p;
        }
    }

    fn push_front(&mut self, i: usize) {
        self.nodes[i].prev = NIL;
        self.nodes[i].next = self.head;
        if self.head != NIL {
            let h = self.head;
            self.nodes[h].prev = i;
        } else {
            self.tail = i;
        }
        self.head = i;
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_ascii_whitespace();

    let cap: usize = it.next().unwrap().parse().unwrap();
    let q: usize = it.next().unwrap().parse().unwrap();

    let mut lru = Lru::new(cap);
    let mut out = String::new();

    for _ in 0..q {
        let op = it.next().unwrap();
        let k: i64 = it.next().unwrap().parse().unwrap();
        if op == "PUT" {
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = lru.map.get(&k) {
                lru.nodes[i].val = v;
                lru.detach(i);
                lru.push_front(i);
            } else {
                let idx;
                if lru.map.len() == lru.cap {
                    let t = lru.tail;
                    lru.detach(t);
                    let evk = lru.nodes[t].key;
                    lru.map.remove(&evk);
                    writeln!(out, "EVICT {}", evk).unwrap();
                    lru.nodes[t] = Node { key: k, val: v, prev: NIL, next: NIL };
                    idx = t;
                } else {
                    lru.nodes.push(Node { key: k, val: v, prev: NIL, next: NIL });
                    idx = lru.nodes.len() - 1;
                }
                lru.push_front(idx);
                lru.map.insert(k, idx);
            }
        } else {
            // GET
            if let Some(&i) = lru.map.get(&k) {
                let v = lru.nodes[i].val;
                writeln!(out, "{}", v).unwrap();
                lru.detach(i);
                lru.push_front(i);
            } else {
                out.push_str("NONE\n");
            }
        }
    }

    out.push_str("STATE");
    let mut cur = lru.head;
    while cur != NIL {
        write!(out, " {}", lru.nodes[cur].key).unwrap();
        cur = lru.nodes[cur].next;
    }
    out.push('\n');

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
    handle.flush().unwrap();
}
