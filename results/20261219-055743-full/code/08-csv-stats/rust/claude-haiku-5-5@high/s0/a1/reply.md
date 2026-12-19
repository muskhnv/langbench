```rust
use std::io::{self, Read, Write};

fn parse(data: &[u8]) -> Vec<Vec<Vec<u8>>> {
    let mut recs: Vec<Vec<Vec<u8>>> = Vec::new();
    let n = data.len();
    let mut i = 0usize;
    while i < n {
        let mut rec: Vec<Vec<u8>> = Vec::new();
        loop {
            let mut f: Vec<u8> = Vec::new();
            if i < n && data[i] == b'"' {
                i += 1;
                loop {
                    if i >= n {
                        break;
                    }
                    if data[i] == b'"' {
                        if i + 1 < n && data[i + 1] == b'"' {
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
                // skip any unexpected trailing bytes up to delimiter
                while i < n && data[i] != b',' && data[i] != b'\n' {
                    i += 1;
                }
            } else {
                while i < n && data[i] != b',' && data[i] != b'\n' {
                    f.push(data[i]);
                    i += 1;
                }
            }
            rec.push(f);
            if i >= n {
                break;
            }
            if data[i] == b',' {
                i += 1;
                continue;
            }
            // newline
            i += 1;
            break;
        }
        recs.push(rec);
    }
    recs
}

fn is_int(s: &[u8]) -> bool {
    let digits = if !s.is_empty() && s[0] == b'-' { &s[1..] } else { s };
    !digits.is_empty() && digits.iter().all(|c| c.is_ascii_digit())
}

fn int_val(s: &[u8]) -> i64 {
    let (neg, digits) = if !s.is_empty() && s[0] == b'-' {
        (true, &s[1..])
    } else {
        (false, s)
    };
    let mut v: i64 = 0;
    for &c in digits {
        v = v * 10 + (c - b'0') as i64;
    }
    if neg { -v } else { v }
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let recs = parse(&data);
    let mut out: Vec<u8> = Vec::new();
    if recs.is_empty() {
        io::stdout().write_all(&out).unwrap();
        return;
    }
    let header = &recs[0];
    let ncols = header.len();
    for c in 0..ncols {
        let mut cnt: u64 = 0;
        let mut all_int = true;
        let mut mn: i64 = i64::MAX;
        let mut mx: i64 = i64::MIN;
        let mut sum: i64 = 0;
        let mut maxlen: usize = 0;
        for r in recs.iter().skip(1) {
            let v: &[u8] = match r.get(c) {
                Some(x) => x,
                None => &[],
            };
            if v.is_empty() {
                continue;
            }
            cnt += 1;
            if v.len() > maxlen {
                maxlen = v.len();
            }
            if all_int {
                if is_int(v) {
                    let x = int_val(v);
                    if x < mn {
                        mn = x;
                    }
                    if x > mx {
                        mx = x;
                    }
                    sum += x;
                } else {
                    all_int = false;
                }
            }
        }
        out.extend_from_slice(&header[c]);
        if cnt == 0 {
            out.extend_from_slice(b": empty\n");
        } else if all_int {
            let line = format!(
                ": int count={} min={} max={} sum={}\n",
                cnt, mn, mx, sum
            );
            out.extend_from_slice(line.as_bytes());
        } else {
            let line = format!(": text count={} maxlen={}\n", cnt, maxlen);
            out.extend_from_slice(line.as_bytes());
        }
    }
    io::stdout().write_all(&out).unwrap();
}
```