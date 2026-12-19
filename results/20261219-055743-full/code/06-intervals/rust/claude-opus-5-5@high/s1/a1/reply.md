The approach is to sort the intervals by their left endpoint, then sweep once from left to right:

- Keep a current merged interval `[cl, cr)`.
- If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches, so extend the end with `cr = max(cr, r)`.
- Otherwise, close the current interval and start a new one.

**Total length:** coordinates lie in [-10^18, 10^18], so the union length is at most 2·10^18. That fits in an `i64`. The sum is accumulated in `i128` anyway, so there is no risk of overflow with overflow checks enabled.

**Empty input:** when `n = 0`, the program prints `0` for the count and `0` for the total length.

Input is read all at once and output is collected in one buffer, so up to 200 000 lines are handled quickly. Sorting makes the whole solution O(n log n).

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let n: usize = match it.next() {
        Some(x) => x.parse().unwrap(),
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
    out.push_str(&format!("{}\n", res.len()));
    let mut total: i128 = 0;
    for &(l, r) in &res {
        out.push_str(&format!("{} {}\n", l, r));
        total += r as i128 - l as i128;
    }
    out.push_str(&format!("{}\n", total));
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```