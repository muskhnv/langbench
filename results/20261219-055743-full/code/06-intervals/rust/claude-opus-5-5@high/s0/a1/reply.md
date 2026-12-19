The approach is to sort and then sweep:

1. **Sort** the intervals by their left endpoint `l`.
2. **Sweep** through them in order, keeping the current merged interval `[cl, cr)`.
   - If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches. Extend `cr` to `max(cr, r)`.
   - Otherwise, close the current interval and start a new one.
3. **Sum the lengths** as the merged intervals are emitted. The union can span up to 2·10^18, which still fits in `i64`, but `i128` is used for the total to be safe.
4. **Output** is built in a single buffer. For `n = 0`, the program prints `0` followed by a total of `0`.

Sorting dominates, so the running time is O(n log n).

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_ascii_whitespace();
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
    let mut merged: Vec<(i64, i64)> = Vec::new();
    for (l, r) in v {
        if let Some(last) = merged.last_mut() {
            if l <= last.1 {
                if r > last.1 {
                    last.1 = r;
                }
                continue;
            }
        }
        merged.push((l, r));
    }
    let mut out = String::with_capacity(merged.len() * 42 + 64);
    use std::fmt::Write as FW;
    writeln!(out, "{}", merged.len()).unwrap();
    let mut total: i128 = 0;
    for &(l, r) in &merged {
        writeln!(out, "{} {}", l, r).unwrap();
        total += (r as i128) - (l as i128);
    }
    writeln!(out, "{}", total).unwrap();
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```