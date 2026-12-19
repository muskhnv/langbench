```rust
use std::io::{self, Read, Write};

fn is_int(v: &[u8]) -> bool {
    if v.is_empty() {
        return false;
    }
    let mut s = 0;
    if v[0] == b'-' {
        s = 1;
    }
    if s >= v.len() {
        return false;
    }
    v[s..].iter().all(|b| b.is_ascii_digit())
}

fn parse_int(v: &[u8]) -> i64 {
    let (neg, digits) = if v[0] == b'-' { (true, &v[1..]) } else { (false, v) };
    let mut val: i64 = 0;
    for &b in digits {
        val = val * 10 + (b - b'0') as i64;
    }
    if neg { -val } else { val }
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let len = data.len();

    let mut recs: Vec<Vec<Vec<u8>>> = Vec::new();
    let mut i = 0usize;
    while i < len {
        let mut rec: Vec<Vec<u8>> = Vec::new();
        loop {
            let mut f: Vec<u8> = Vec::new();
            if i < len && data[i] == b'"' {
                i += 1;
                loop {
                    if i >= len {
                        break;
                    }
                    if data[i] == b'"' {
                        if i + 1 < len && data[i + 1] == b'"' {
                            f.push(b'"');
                            i += 2;
                        } else {
                            i += 1;
                            break;
                        }
                    } else {
                        f.push(data[i]);
                        i += 1;
                    }
                }
                // skip any unexpected trailing bytes before delimiter
                while i < len && data[i] != b',' && data[i] != b'\n' {
                    i += 1;
                }
            } else {
                while i < len && data[i] != b',' && data[i] != b'\n' {
                    f.push(data[i]);
                    i += 1;
                }
            }
            rec.push(f);
            if i < len && data[i] == b',' {
                i += 1;
                continue;
            }
            if i < len && data[i] == b'\n' {
                i += 1;
            }
            break;
        }
        recs.push(rec);
    }

    let mut out: Vec<u8> = Vec::new();
    if recs.is_empty() {
        return;
    }
    let header = &recs[0];
    let ncols = header.len();

    for c in 0..ncols {
        let mut n: u64 = 0;
        let mut all_int = true;
        let mut min: i64 = i64::MAX;
        let mut max: i64 = i64::MIN;
        let mut sum: i64 = 0;
        let mut maxlen: usize = 0;

        for r in recs.iter().skip(1) {
            let v: &[u8] = match r.get(c) {
                Some(x) => x.as_slice(),
                None => &[],
            };
            if v.len() > maxlen {
                maxlen = v.len();
            }
            if v.is_empty() {
                continue;
            }
            n += 1;
            if all_int {
                if is_int(v) {
                    let x = parse_int(v);
                    if x < min {
                        min = x;
                    }
                    if x > max {
                        max = x;
                    }
                    sum += x;
                } else {
                    all_int = false;
                }
            }
        }

        out.extend_from_slice(&header[c]);
        if n == 0 {
            out.extend_from_slice(b": empty\n");
        } else if all_int {
            out.extend_from_slice(
                format!(": int count={} min={} max={} sum={}\n", n, min, max, sum).as_bytes(),
            );
        } else {
            out.extend_from_slice(
                format!(": text count={} maxlen={}\n", n, maxlen).as_bytes(),
            );
        }
    }

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(&out).unwrap();
    lock.flush().unwrap();
}
```