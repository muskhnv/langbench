```rust
use std::collections::HashMap;
use std::io::{self, Read, Write};

fn main() {
    let mut buf: Vec<u8> = Vec::new();
    io::stdin().read_to_end(&mut buf).expect("failed to read stdin");

    // Split off the first line, which contains K.
    let (first, rest): (&[u8], &[u8]) = match buf.iter().position(|&b| b == b'\n') {
        Some(pos) => (&buf[..pos], &buf[pos + 1..]),
        None => (&buf[..], &buf[buf.len()..]),
    };

    let k: usize = std::str::from_utf8(first)
        .unwrap_or("")
        .trim()
        .parse()
        .unwrap_or(0);

    let mut counts: HashMap<Vec<u8>, u64> = HashMap::new();
    let mut word: Vec<u8> = Vec::new();

    for &b in rest {
        if b.is_ascii_alphabetic() {
            word.push(b.to_ascii_lowercase());
        } else if !word.is_empty() {
            if let Some(c) = counts.get_mut(word.as_slice()) {
                *c += 1;
            } else {
                counts.insert(word.clone(), 1);
            }
            word.clear();
        }
    }
    if !word.is_empty() {
        if let Some(c) = counts.get_mut(word.as_slice()) {
            *c += 1;
        } else {
            counts.insert(word.clone(), 1);
        }
        word.clear();
    }

    let mut entries: Vec<(Vec<u8>, u64)> = counts.into_iter().collect();
    entries.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for (w, c) in entries.iter().take(k) {
        out.write_all(w).unwrap();
        writeln!(out, " {}", c).unwrap();
    }
    out.flush().unwrap();
}
```