This uses a `HashMap` from key to (value, timestamp) plus a `BTreeMap` from timestamp to key. The smallest timestamp is the least recently used key, so eviction pops the first entry, and the final state lists the keys in reverse timestamp order. Each operation is O(log C).

```rust
use std::collections::{BTreeMap, HashMap};
use std::fmt::Write as FmtWrite;
use std::io::{self, Read, Write};

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();

    let c: usize = it.next().unwrap().parse().unwrap();
    let q: usize = it.next().unwrap().parse().unwrap();

    // key -> (value, timestamp)
    let mut map: HashMap<i64, (i64, u64)> = HashMap::with_capacity(c * 2 + 1);
    // timestamp -> key, smallest timestamp = least recently used
    let mut order: BTreeMap<u64, i64> = BTreeMap::new();
    let mut clock: u64 = 0;
    let mut out = String::new();

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            clock += 1;
            if let Some(&(_, st)) = map.get(&k) {
                order.remove(&st);
                map.insert(k, (v, clock));
                order.insert(clock, k);
            } else {
                if map.len() >= c {
                    let (st, ek) = order.pop_first().unwrap();
                    let _ = st;
                    map.remove(&ek);
                    writeln!(out, "EVICT {}", ek).unwrap();
                }
                map.insert(k, (v, clock));
                order.insert(clock, k);
            }
        } else {
            // GET
            let k: i64 = it.next().unwrap().parse().unwrap();
            clock += 1;
            if let Some(&(val, st)) = map.get(&k) {
                writeln!(out, "{}", val).unwrap();
                order.remove(&st);
                map.insert(k, (val, clock));
                order.insert(clock, k);
            } else {
                out.push_str("NONE\n");
            }
        }
    }

    out.push_str("STATE");
    for (_, &k) in order.iter().rev() {
        out.push(' ');
        write!(out, "{}", k).unwrap();
    }
    out.push('\n');

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}
```