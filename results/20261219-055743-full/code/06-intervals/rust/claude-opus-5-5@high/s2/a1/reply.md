The approach is to sort the intervals by their left end, then sweep through them once and merge as we go:

1. Sort all intervals by `l`.
2. Keep a "current" merged interval. For each next interval `[l, r)`:
   - If `l <= cur_r`, it overlaps or touches the current one, so extend `cur_r = max(cur_r, r)`.
   - Otherwise, close the current interval and start a new one at `[l, r)`.
3. Print the merged intervals in order, then sum `r - l` over them.

The total length can reach 2·10^18. That fits in `i64`, but the sum uses `i128` for extra safety. When `n = 0`, the program prints `0` for the count and `0` for the length.

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let n: usize = match it.next() {
        Some(t) => t.parse().unwrap(),
        None => 0,
    };
    let mut v: Vec<(i64, i64)> = Vec::with_capacity(n);
    for _ in 0..n {
        let l: i64 = it.next().unwrap().parse().unwrap();
        let r: i64 = it.next().unwrap().parse().unwrap();
        v.push((l, r));
    }
    v.sort_unstable();
    let mut res: Vec<(i64, i64)> = Vec::new();
    for (l, r) in v {
        if let Some(last) = res.last_mut() {
            if l <= last.1 {
                if r > last.1 {
                    last.1 = r;
                }
                continue;
            }
        }
        res.push((l, r));
    }
    let mut out = String::with_capacity(res.len() * 40 + 64);
    let mut total: i128 = 0;
    out.push_str(&format!("{}\n", res.len()));
    for &(l, r) in &res {
        total += r as i128 - l as i128;
        out.push_str(&format!("{} {}\n", l, r));
    }
    out.push_str(&format!("{}\n", total));
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```