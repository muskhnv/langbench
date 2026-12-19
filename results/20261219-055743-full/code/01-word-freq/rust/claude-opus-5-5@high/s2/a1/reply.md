Approach: read all of stdin as raw bytes so any non-UTF-8 content can't cause a failure.

1. **Parse K.** Locate the first newline. Everything before it is the first line; trim it and parse it as K. Everything after it is the text. If there is no newline, the first line is the whole input and the text is empty.
2. **Extract words.** Scan the text byte by byte. Each ASCII letter is lowercased and appended to the current word. Any other byte ends the current word; at that point, if the word is non-empty, increment its count in a `HashMap<Vec<u8>, u64>`. A word still open at the end of the text is counted too.
3. **Sort.** Order entries by count descending, then by word ascending. Comparing the `Vec<u8>` keys gives byte order.
4. **Output.** Print the first K entries through a buffered writer.

```rust
use std::io::{self, Read, Write};
use std::collections::HashMap;

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let (first, text): (&[u8], &[u8]) = match data.iter().position(|&b| b == b'\n') {
        Some(p) => (&data[..p], &data[p + 1..]),
        None => (&data[..], &[]),
    };
    let ks = String::from_utf8_lossy(first);
    let k: usize = ks.trim().parse().unwrap_or(0);

    let mut map: HashMap<Vec<u8>, u64> = HashMap::new();
    let mut cur: Vec<u8> = Vec::new();
    for &b in text {
        if b.is_ascii_alphabetic() {
            cur.push(b.to_ascii_lowercase());
        } else if !cur.is_empty() {
            *map.entry(std::mem::take(&mut cur)).or_insert(0) += 1;
        }
    }
    if !cur.is_empty() {
        *map.entry(cur).or_insert(0) += 1;
    }

    let mut v: Vec<(Vec<u8>, u64)> = map.into_iter().collect();
    v.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for (w, c) in v.iter().take(k) {
        out.write_all(w).unwrap();
        writeln!(out, " {}", c).unwrap();
    }
}
```