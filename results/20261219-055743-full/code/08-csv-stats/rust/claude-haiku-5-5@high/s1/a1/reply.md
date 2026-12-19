```rust
use std::io::{self, Read, Write};

fn is_int(v: &[u8]) -> bool {
    let s = if !v.is_empty() && v[0] == b'-' { &v[1..] } else { v };
    !s.is_empty() && s.iter().all(|c| c.is_ascii_digit())
}

fn parse_int(v: &[u8]) -> i128 {
    let (neg, s) = if !v.is_empty() && v[0] == b'-' { (true, &v[1..]) } else { (false, v) };
    let mut val: i128 = 0;
    for &c in s {
        val = val * 10 + (c - b'0') as i128;
    }
    if neg { -val } else { val }
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let n = data.len();

    let mut records: Vec<Vec<Vec<u8>>> = Vec::new();
    let mut rec: Vec<Vec<u8>> = Vec::new();
    let mut field: Vec<u8> = Vec::new();
    let mut i = 0usize;
    while i < n {
        let c = data[i];
        if c == b'"' {
            // quoted field (quote only appears at field start)
            i += 1;
            while i < n {
                if data[i] == b'"' {
                    if i + 1 < n && data[i + 1] == b'"' {
                        field.push(b'"');
                        i += 2;
                    } else {
                        i += 1;
                        break;
                    }
                } else {
                    field.push(data[i]);
                    i += 1;
                }
            }
        } else if c == b',' {
            rec.push(std::mem::take(&mut field));
            i += 1;
        } else if c == b'\n' {
            rec.push(std::mem::take(&mut field));
            records.push(std::mem::take(&mut rec));
            i += 1;
        } else {
            field.push(c);
            i += 1;
        }
    }
    if !field.is_empty() || !rec.is_empty() {
        rec.push(field);
        records.push(rec);
    }

    let mut out: Vec<u8> = Vec::new();
    if records.is_empty() {
        io::stdout().write_all(&out).unwrap();
        return;
    }

    let header = records[0].clone();
    let ncols = header.len();
    let body = &records[1..];

    for j in 0..ncols {
        out.extend_from_slice(&header[j]);
        let mut count: u64 = 0;
        let mut all_int = true;
        let mut min: i128 = i128::MAX;
        let mut max: i128 = i128::MIN;
        let mut sum: i128 = 0;
        let mut maxlen: usize = 0;
        for r in body {
            let v: &[u8] = match r.get(j) {
                Some(x) => x.as_slice(),
                None => &[],
            };
            if v.is_empty() {
                continue;
            }
            count += 1;
            if v.len() > maxlen {
                maxlen = v.len();
            }
            if all_int {
                if is_int(v) {
                    let x = parse_int(v);
                    if x < min { min = x; }
                    if x > max { max = x; }
                    sum += x;
                } else {
                    all_int = false;
                }
            }
        }
        if count == 0 {
            out.extend_from_slice(b": empty\n");
        } else if all_int {
            write!(out, ": int count={} min={} max={} sum={}\n", count, min, max, sum).unwrap();
        } else {
            write!(out, ": text count={} maxlen={}\n", count, maxlen).unwrap();
        }
    }

    io::stdout().write_all(&out).unwrap();
}
```