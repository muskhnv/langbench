This sorts the intervals by left endpoint, then sweeps once, extending the current merged interval whenever the next one starts at or before its right end (so touching intervals merge). The union length is at most 2·10^18, so `i64` is enough, and `overflow-checks=on` is harmless here. For `n = 0` it prints `0` and `0`.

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

    v.sort();

    let mut merged: Vec<(i64, i64)> = Vec::new();
    for &(l, r) in &v {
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

    let mut total: i64 = 0;
    for &(l, r) in &merged {
        total += r - l;
    }

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    writeln!(out, "{}", merged.len()).unwrap();
    for &(l, r) in &merged {
        writeln!(out, "{} {}", l, r).unwrap();
    }
    writeln!(out, "{}", total).unwrap();
}
```