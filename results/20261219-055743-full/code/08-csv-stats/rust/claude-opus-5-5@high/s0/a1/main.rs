use std::io::{self, Read, Write};

fn parse_int(v: &[u8]) -> Option<i128> {
    let (neg, digits) = if !v.is_empty() && v[0] == b'-' { (true, &v[1..]) } else { (false, v) };
    if digits.is_empty() {
        return None;
    }
    let mut acc: i128 = 0;
    for &c in digits {
        if !(b'0'..=b'9').contains(&c) {
            return None;
        }
        acc = acc * 10 + (c - b'0') as i128;
        if acc > 1_000_000_000_000_000_000_000i128 {
            acc = 1_000_000_000_000_000_000_000i128;
        }
    }
    Some(if neg { -acc } else { acc })
}

struct Stat {
    count: u64,
    maxlen: usize,
    nonint: bool,
    min: i128,
    max: i128,
    sum: i128,
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let n = data.len();
    let mut i = 0usize;
    let mut header: Vec<Vec<u8>> = Vec::new();
    let mut stats: Vec<Stat> = Vec::new();
    let mut first = true;

    loop {
        if i >= n {
            break;
        }
        let mut col = 0usize;
        loop {
            // parse a field
            let mut val: Vec<u8> = Vec::new();
            if i < n && data[i] == b'"' {
                i += 1;
                while i < n {
                    if data[i] == b'"' {
                        if i + 1 < n && data[i + 1] == b'"' {
                            val.push(b'"');
                            i += 2;
                        } else {
                            i += 1;
                            break;
                        }
                    } else {
                        val.push(data[i]);
                        i += 1;
                    }
                }
            } else {
                while i < n && data[i] != b',' && data[i] != b'\n' {
                    val.push(data[i]);
                    i += 1;
                }
            }
            // process field
            if first {
                header.push(val);
                stats.push(Stat { count: 0, maxlen: 0, nonint: false, min: i128::MAX, max: i128::MIN, sum: 0 });
            } else if col < stats.len() {
                let s = &mut stats[col];
                if val.len() > s.maxlen {
                    s.maxlen = val.len();
                }
                if !val.is_empty() {
                    s.count += 1;
                    match parse_int(&val) {
                        Some(x) => {
                            if x < s.min { s.min = x; }
                            if x > s.max { s.max = x; }
                            s.sum += x;
                        }
                        None => s.nonint = true,
                    }
                }
            }
            col += 1;
            if i < n && data[i] == b',' {
                i += 1;
                continue;
            }
            if i < n && data[i] == b'\n' {
                i += 1;
            }
            break;
        }
        first = false;
    }

    let stdout = io::stdout();
    let mut out = stdout.lock();
    for (h, s) in header.iter().zip(stats.iter()) {
        let name = String::from_utf8_lossy(h);
        if s.count == 0 {
            writeln!(out, "{}: empty", name).unwrap();
        } else if !s.nonint {
            writeln!(out, "{}: int count={} min={} max={} sum={}", name, s.count, s.min, s.max, s.sum).unwrap();
        } else {
            writeln!(out, "{}: text count={} maxlen={}", name, s.count, s.maxlen).unwrap();
        }
    }
}
