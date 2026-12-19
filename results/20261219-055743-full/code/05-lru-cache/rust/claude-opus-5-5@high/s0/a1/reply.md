Approach: a HashMap from key to node index, plus a doubly linked list stored in arrays (`prev`, `next`). Every operation is then O(1).

**Data layout**
- Node 0 is a sentinel. `next[0]` is the most recently used node (head) and `prev[0]` is the least recently used node (tail).
- Nodes are allocated as new keys arrive.
- On eviction, the evicted node's slot is reused for the new key. This keeps the node count at most C + 1.

**Operations**
- `PUT` on an existing key: update the value, unlink the node, and push it to the front.
- `PUT` on a new key with a full cache: take the tail node, remove its key from the map, and print `EVICT`. Then reuse that slot for the new key and push it to the front.
- `PUT` on a new key with spare room: allocate a fresh node and push it to the front.
- `GET` on a present key: print the value, unlink the node, and push it to the front.
- `GET` on a missing key: print `NONE`.

**Final STATE line**: walk from `next[0]` until reaching the sentinel again, printing each key.

**I/O**: read all of stdin at once, split on whitespace, and write output through a `String` buffer.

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
    let mut map: HashMap<i64, usize> = HashMap::with_capacity(c.min(q) * 2 + 4);
    let mut prev: Vec<usize> = vec![0];
    let mut next: Vec<usize> = vec![0];
    let mut keys: Vec<i64> = vec![0];
    let mut vals: Vec<i64> = vec![0];
    let mut out = String::new();

    fn unlink(prev: &mut [usize], next: &mut [usize], i: usize) {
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

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                vals[i] = v;
                unlink(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                let i;
                if map.len() >= c {
                    let t = prev[0];
                    unlink(&mut prev, &mut next, t);
                    map.remove(&keys[t]);
                    writeln!(out, "EVICT {}", keys[t]).unwrap();
                    i = t;
                    keys[i] = k;
                    vals[i] = v;
                } else {
                    i = keys.len();
                    keys.push(k);
                    vals.push(v);
                    prev.push(0);
                    next.push(0);
                }
                map.insert(k, i);
                push_front(&mut prev, &mut next, i);
            }
        } else {
            let k: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                writeln!(out, "{}", vals[i]).unwrap();
                unlink(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                out.push_str("NONE\n");
            }
        }
    }
    out.push_str("STATE");
    let mut cur = next[0];
    while cur != 0 {
        write!(out, " {}", keys[cur]).unwrap();
        cur = next[cur];
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```