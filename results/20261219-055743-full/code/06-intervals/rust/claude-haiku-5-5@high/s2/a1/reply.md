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

    let mut total: i128 = 0;
    for &(l, r) in &merged {
        total += (r as i128) - (l as i128);
    }

    let mut out = String::new();
    out.push_str(&format!("{}\n", merged.len()));
    for &(l, r) in &merged {
        out.push_str(&format!("{} {}\n", l, r));
    }
    out.push_str(&format!("{}\n", total));

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
}
```