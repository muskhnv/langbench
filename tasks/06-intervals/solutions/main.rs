use std::fmt::Write as _;
use std::io::{self, Read, Write};

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace().map(|x| x.parse::<i64>().unwrap());
    let n = it.next().unwrap_or(0) as usize;
    let mut v: Vec<(i64, i64)> = (0..n).map(|_| (it.next().unwrap(), it.next().unwrap())).collect();
    v.sort_unstable();
    let mut m: Vec<(i64, i64)> = Vec::new();
    for (l, r) in v {
        if let Some(last) = m.last_mut() {
            if l <= last.1 {
                last.1 = last.1.max(r);
                continue;
            }
        }
        m.push((l, r));
    }
    let mut out = String::new();
    writeln!(out, "{}", m.len()).unwrap();
    let mut total: i64 = 0;
    for (l, r) in &m {
        writeln!(out, "{} {}", l, r).unwrap();
        total += r - l;
    }
    writeln!(out, "{}", total).unwrap();
    io::stdout().write_all(out.as_bytes()).unwrap();
}
