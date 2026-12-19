```rust
use std::collections::HashMap;
use std::io::{self, Read, Write};

fn main() {
    let mut buf = Vec::new();
    io::stdin().read_to_end(&mut buf).unwrap();

    // First line contains K.
    let pos = buf.iter().position(|&b| b == b'\n').unwrap_or(buf.len());
    let first = String::from_utf8_lossy(&buf[..pos]);
    let k: usize = first.trim().parse().unwrap_or(0);

    let text: &[u8] = if pos < buf.len() { &buf[pos + 1..] } else { &[] };

    let mut counts: HashMap<Vec<u8>, u64> = HashMap::new();
    let mut cur: Vec<u8> = Vec::new();
    for &b in text {
        if b.is_ascii_alphabetic() {
            cur.push(b.to_ascii_lowercase());
        } else if !cur.is_empty() {
            *counts.entry(std::mem::take(&mut cur)).or_insert(0) += 1;
        }
    }
    if !cur.is_empty() {
        *counts.entry(std::mem::take(&mut cur)).or_insert(0) += 1;
    }

    let mut v: Vec<(Vec<u8>, u64)> = counts.into_iter().collect();
    v.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for (word, c) in v.into_iter().take(k) {
        let w = String::from_utf8(word).unwrap();
        writeln!(out, "{} {}", w, c).unwrap();
    }
    out.flush().unwrap();
}
```