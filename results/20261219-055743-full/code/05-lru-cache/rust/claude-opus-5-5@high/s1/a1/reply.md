Approach: keep the cache as a doubly linked list stored in vectors (`prev`, `next`, `keys`, `vals`) with a sentinel node at index 0, plus a `HashMap<i64, usize>` from key to node index.

- **Order:** `next` from the head (the sentinel) walks from most to least recently used. The least recently used node is `prev[0]`.
- **Node reuse:** at most `C + 1` nodes are ever allocated. When the cache is full, the evicted node is reused for the new key.
- **GET:** if the key is present, unlink its node, relink it at the front, and print its value. Otherwise print `NONE`.
- **PUT, existing key:** update the value and move the node to the front.
- **PUT, new key, cache full:** take the tail node, print `EVICT <key>`, and remove its key from the map. Then reuse the node: set its key and value, record it in the map, and move it to the front.
- **PUT, new key, cache not full:** allocate a new node and insert it at the front.
- **End:** print `STATE`, then walk from `next[0]` until back at the sentinel, printing each key.

Input is read all at once and split on whitespace. Output is buffered in a single `String`.

```rust
use std::collections::HashMap;
use std::io::{self, Read, Write};
use std::fmt::Write as FW;

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let c: usize = it.next().unwrap().parse().unwrap();
    let q: usize = it.next().unwrap().parse().unwrap();
    let mut prev = vec![0usize; 1];
    let mut next = vec![0usize; 1];
    let mut keys = vec![0i64; 1];
    let mut vals = vec![0i64; 1];
    let mut map: HashMap<i64, usize> = HashMap::with_capacity(c.min(q) + 1);
    let mut out = String::new();

    fn unlink(prev: &mut Vec<usize>, next: &mut Vec<usize>, x: usize) {
        let p = prev[x];
        let n = next[x];
        next[p] = n;
        prev[n] = p;
    }
    fn push_front(prev: &mut Vec<usize>, next: &mut Vec<usize>, x: usize) {
        let n = next[0];
        next[x] = n;
        prev[x] = 0;
        prev[n] = x;
        next[0] = x;
    }

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&x) = map.get(&k) {
                vals[x] = v;
                unlink(&mut prev, &mut next, x);
                push_front(&mut prev, &mut next, x);
            } else {
                let x;
                if map.len() >= c {
                    x = prev[0];
                    let ok = keys[x];
                    writeln!(out, "EVICT {}", ok).unwrap();
                    map.remove(&ok);
                    unlink(&mut prev, &mut next, x);
                } else {
                    x = keys.len();
                    keys.push(0);
                    vals.push(0);
                    prev.push(0);
                    next.push(0);
                }
                keys[x] = k;
                vals[x] = v;
                map.insert(k, x);
                push_front(&mut prev, &mut next, x);
            }
        } else {
            let k: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&x) = map.get(&k) {
                writeln!(out, "{}", vals[x]).unwrap();
                unlink(&mut prev, &mut next, x);
                push_front(&mut prev, &mut next, x);
            } else {
                out.push_str("NONE\n");
            }
        }
    }
    out.push_str("STATE");
    let mut x = next[0];
    while x != 0 {
        write!(out, " {}", keys[x]).unwrap();
        x = next[x];
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```