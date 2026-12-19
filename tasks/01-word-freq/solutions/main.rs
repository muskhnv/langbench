use std::collections::HashMap;
use std::io::{self, Read, Write};

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();

    let (first, text) = match data.iter().position(|&b| b == b'\n') {
        Some(i) => (&data[..i], &data[i + 1..]),
        None => (&data[..], &data[data.len()..]),
    };
    let k: usize = std::str::from_utf8(first).unwrap().trim().parse().unwrap();

    let mut counts: HashMap<Vec<u8>, u64> = HashMap::new();
    for word in text
        .split(|b| !b.is_ascii_alphabetic())
        .filter(|w| !w.is_empty())
    {
        let lower = word.to_ascii_lowercase();
        *counts.entry(lower).or_insert(0) += 1;
    }

    let mut ranked: Vec<(Vec<u8>, u64)> = counts.into_iter().collect();
    ranked.sort_unstable_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));

    let mut out = Vec::new();
    for (word, n) in ranked.iter().take(k) {
        out.extend_from_slice(word);
        writeln!(out, " {n}").unwrap();
    }
    io::stdout().write_all(&out).unwrap();
}
