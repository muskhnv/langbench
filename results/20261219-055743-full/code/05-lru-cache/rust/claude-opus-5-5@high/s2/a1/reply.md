Approach: keep the cache as a doubly linked list stored in arrays, plus a `HashMap` from key to node index. The list is ordered from most to least recently used.

- **Nodes.** Node slots live in vectors `key`, `val`, `prev` and `next`. Index 0 is a sentinel head whose `next` is the most recently used node and whose `prev` is the least recently used node.
- **GET.** Look the key up in the map. On a hit, unlink the node, re-insert it right after the head, and print its value. On a miss, print `NONE`.
- **PUT, key present.** Update the value and move the node to the front.
- **PUT, key absent, cache full.** Evict the tail node (`prev[0]`): print `EVICT <key>`, remove it from the map and unlink it. Its slot is then reused for the new key.
- **PUT, key absent, cache not full.** Allocate a fresh slot. The cache never holds more than `C` entries, so there are at most `C + 1` slots including the sentinel.
- **Final line.** Walk from `next[0]` until returning to 0, printing keys after `STATE`.

Each operation costs O(1) expected time. Input is read all at once, and output goes into a `String` that is written once at the end.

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
    let mut key: Vec<i64> = vec![0];
    let mut val: Vec<i64> = vec![0];
    let mut prev: Vec<usize> = vec![0];
    let mut next: Vec<usize> = vec![0];
    let mut map: HashMap<i64, usize> = HashMap::with_capacity(c.min(q) + 1);
    let mut out = String::new();

    fn unlink(prev: &mut Vec<usize>, next: &mut Vec<usize>, i: usize) {
        let p = prev[i];
        let n = next[i];
        next[p] = n;
        prev[n] = p;
    }
    fn push_front(prev: &mut Vec<usize>, next: &mut Vec<usize>, i: usize) {
        let n = next[0];
        next[i] = n;
        prev[i] = 0;
        prev[n] = i;
        next[0] = i;
    }

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                val[i] = v;
                unlink(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                let i;
                if map.len() >= c {
                    let t = prev[0];
                    writeln!(out, "EVICT {}", key[t]).unwrap();
                    map.remove(&key[t]);
                    unlink(&mut prev, &mut next, t);
                    i = t;
                    key[i] = k;
                    val[i] = v;
                } else {
                    i = key.len();
                    key.push(k);
                    val.push(v);
                    prev.push(0);
                    next.push(0);
                }
                map.insert(k, i);
                push_front(&mut prev, &mut next, i);
            }
        } else {
            let k: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                writeln!(out, "{}", val[i]).unwrap();
                unlink(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                out.push_str("NONE\n");
            }
        }
    }
    out.push_str("STATE");
    let mut i = next[0];
    while i != 0 {
        write!(out, " {}", key[i]).unwrap();
        i = next[i];
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```