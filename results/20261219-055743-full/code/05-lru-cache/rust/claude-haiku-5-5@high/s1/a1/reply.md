This is an O(1)-per-operation LRU cache: a `HashMap` maps each key to a slot index, and an array-based doubly linked list (with sentinel node 0) tracks recency. When the cache is full, the tail slot is reused for the new key, so no slots are allocated beyond `C`. I haven't compiled or run it.

```rust
use std::collections::HashMap;
use std::fmt::Write as FmtWrite;
use std::io::{self, Read, Write};

fn detach(prev: &mut [usize], next: &mut [usize], i: usize) {
    let p = prev[i];
    let n = next[i];
    next[p] = n;
    prev[n] = p;
}

fn push_front(prev: &mut [usize], next: &mut [usize], i: usize) {
    let h = next[0];
    next[i] = h;
    prev[i] = 0;
    prev[h] = i;
    next[0] = i;
}

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();

    let c: usize = it.next().unwrap().parse().unwrap();
    let q: usize = it.next().unwrap().parse().unwrap();

    let mut map: HashMap<i64, usize> = HashMap::with_capacity(c * 2 + 1);
    let mut keys = vec![0i64; c + 1];
    let mut vals = vec![0i64; c + 1];
    let mut prev = vec![0usize; c + 1];
    let mut next = vec![0usize; c + 1];
    let mut used: usize = 0;

    let mut out = String::with_capacity(1 << 16);

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                vals[i] = v;
                detach(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                let slot;
                if used == c {
                    let lru = prev[0];
                    writeln!(out, "EVICT {}", keys[lru]).unwrap();
                    map.remove(&keys[lru]);
                    detach(&mut prev, &mut next, lru);
                    slot = lru;
                } else {
                    used += 1;
                    slot = used;
                }
                keys[slot] = k;
                vals[slot] = v;
                push_front(&mut prev, &mut next, slot);
                map.insert(k, slot);
            }
        } else {
            // GET
            let k: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                writeln!(out, "{}", vals[i]).unwrap();
                detach(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                out.push_str("NONE\n");
            }
        }
    }

    out.push_str("STATE");
    let mut i = next[0];
    while i != 0 {
        out.push(' ');
        write!(out, "{}", keys[i]).unwrap();
        i = next[i];
    }
    out.push('\n');

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}
```