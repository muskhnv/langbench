Approach:

1. Read all of stdin as bytes.
2. Find the first newline; the first line is K (trim it, since it may end in `\r`). If there is no newline, the text is empty.
3. Scan the rest byte by byte. Each ASCII letter is lowercased and appended to the current word. Any other byte ends the current word, which is counted in a HashMap.
4. Collect the map entries, sort by count descending, then by word ascending, and print the first K.
5. Write output through a buffered writer.

```rust
use std::collections::HashMap;
use std::io::{self, Read, Write};

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let (first, rest): (&[u8], &[u8]) = match data.iter().position(|&b| b == b'\n') {
        Some(p) => (&data[..p], &data[p + 1..]),
        None => (&data[..], &[]),
    };
    let k: usize = std::str::from_utf8(first)
        .unwrap_or("0")
        .trim()
        .parse()
        .unwrap_or(0);

    let mut map: HashMap<Vec<u8>, u64> = HashMap::new();
    let mut cur: Vec<u8> = Vec::new();
    for &b in rest.iter() {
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

    let mut v: Vec<(Vec<u8>, u64)> = map.into_iter().collect();
    v.sort_unstable_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for (w, c) in v.iter().take(k) {
        out.write_all(w).unwrap();
        writeln!(out, " {}", c).unwrap();
    }
}
```