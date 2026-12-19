This program reads all of stdin as bytes, splits the first line off as `K`, and treats each maximal run of ASCII letters in the rest as a word, lowercased. It counts words in a `HashMap`, sorts by count descending then word ascending, and prints the top `K`. If the first line doesn't parse, it falls back to 1000 so that every word is printed.

```rust
use std::collections::HashMap;
use std::io::{self, Read, Write};

fn main() {
    let mut buf = Vec::new();
    io::stdin().read_to_end(&mut buf).unwrap();

    let pos = buf.iter().position(|&b| b == b'\n');
    let (first, rest): (&[u8], &[u8]) = match pos {
        Some(p) => (&buf[..p], &buf[p + 1..]),
        None => (&buf[..], &buf[buf.len()..]),
    };

    let k: usize = std::str::from_utf8(first)
        .unwrap_or("")
        .trim()
        .parse()
        .unwrap_or(1000);

    let mut counts: HashMap<Vec<u8>, u64> = HashMap::new();
    let mut cur: Vec<u8> = Vec::new();
    for &b in rest {
        if b.is_ascii_alphabetic() {
            cur.push(b.to_ascii_lowercase());
        } else if !cur.is_empty() {
            *counts.entry(cur.clone()).or_insert(0) += 1;
            cur.clear();
        }
    }
    if !cur.is_empty() {
        *counts.entry(cur.clone()).or_insert(0) += 1;
        cur.clear();
    }

    let mut v: Vec<(Vec<u8>, u64)> = counts.into_iter().collect();
    v.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for (w, c) in v.iter().take(k) {
        let s = std::str::from_utf8(w).unwrap();
        writeln!(out, "{} {}", s, c).unwrap();
    }
    out.flush().unwrap();
}
```