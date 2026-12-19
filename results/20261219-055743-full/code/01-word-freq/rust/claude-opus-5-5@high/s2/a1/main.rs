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
