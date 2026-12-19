Approach:

1. Read all of stdin as bytes.
2. Parse `K` from the first line, trimming whitespace and a possible `\r`. The text is everything after the first `\n`; if there is no newline, the text is empty.
3. Scan the text byte by byte. Each maximal run of ASCII letters is one word; lowercase it and count it in a `HashMap<Vec<u8>, usize>`.
4. Sort the entries by count descending, then by word ascending in byte order.
5. Print the first `K` entries through a buffered writer.

```rust
use std::collections::HashMap;
use std::io::{self, Read, Write};

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let (first, text): (&[u8], &[u8]) = match data.iter().position(|&b| b == b'\n') {
        Some(p) => (&data[..p], &data[p + 1..]),
        None => (&data[..], &[]),
    };
    let ks = String::from_utf8_lossy(first);
    let k: usize = ks.trim().parse().unwrap_or(0);

    let mut map: HashMap<Vec<u8>, usize> = HashMap::new();
    let mut cur: Vec<u8> = Vec::new();
    for &b in text.iter() {
        if b.is_ascii_alphabetic() {
            cur.push(b.to_ascii_lowercase());
        } else if !cur.is_empty() {
            if let Some(c) = map.get_mut(&cur) {
                *c += 1;
            } else {
                map.insert(cur.clone(), 1);
            }
            cur.clear();
        }
    }
    if !cur.is_empty() {
        *map.entry(cur).or_insert(0) += 1;
    }

    let mut v: Vec<(Vec<u8>, usize)> = map.into_iter().collect();
    v.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for (w, c) in v.iter().take(k) {
        out.write_all(w).unwrap();
        writeln!(out, " {}", c).unwrap();
    }
}
```