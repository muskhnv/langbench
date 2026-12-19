use std::io::{self, Read, Write};

fn parse_record(b: &[u8], i: &mut usize) -> Vec<Vec<u8>> {
    let n = b.len();
    let mut rec = Vec::new();
    loop {
        let mut f = Vec::new();
        if *i < n && b[*i] == b'"' {
            *i += 1;
            while *i < n {
                if b[*i] == b'"' {
                    if *i + 1 < n && b[*i + 1] == b'"' {
                        f.push(b'"');
                        *i += 2;
                    } else {
                        *i += 1;
                        break;
                    }
                } else {
                    f.push(b[*i]);
                    *i += 1;
                }
            }
        } else {
            while *i < n && b[*i] != b',' && b[*i] != b'\n' {
                f.push(b[*i]);
                *i += 1;
            }
        }
        rec.push(f);
        if *i < n && b[*i] == b',' {
            *i += 1;
            continue;
        } else if *i < n && b[*i] == b'\n' {
            *i += 1;
            break;
        } else {
            break;
        }
    }
    rec
}

fn is_int(v: &[u8]) -> bool {
    let d = if !v.is_empty() && v[0] == b'-' { &v[1..] } else { v };
    !d.is_empty() && d.iter().all(|c| c.is_ascii_digit())
}

fn main() {
    let mut b = Vec::new();
    io::stdin().read_to_end(&mut b).unwrap();
    let n = b.len();
    let mut i = 0usize;
    if n == 0 {
        return;
    }
    let header = parse_record(&b, &mut i);
    let m = header.len();
    let mut count = vec![0u64; m];
    let mut allint = vec![true; m];
    let mut mn = vec![i64::MAX; m];
    let mut mx = vec![i64::MIN; m];
    let mut sum = vec![0i64; m];
    let mut maxlen = vec![0usize; m];
    while i < n {
        let rec = parse_record(&b, &mut i);
        for (c, v) in rec.iter().enumerate() {
            if c >= m {
                break;
            }
            if v.len() > maxlen[c] {
                maxlen[c] = v.len();
            }
            if v.is_empty() {
                continue;
            }
            count[c] += 1;
            if allint[c] {
                if is_int(v) {
                    let s = std::str::from_utf8(v).unwrap();
                    let x: i64 = s.parse().unwrap();
                    if x < mn[c] {
                        mn[c] = x;
                    }
                    if x > mx[c] {
                        mx[c] = x;
                    }
                    sum[c] = sum[c].wrapping_add(x);
                } else {
                    allint[c] = false;
                }
            }
        }
    }
    let mut out = String::new();
    for c in 0..m {
        let h = String::from_utf8_lossy(&header[c]);
        if count[c] == 0 {
            out.push_str(&format!("{}: empty\n", h));
        } else if allint[c] {
            out.push_str(&format!(
                "{}: int count={} min={} max={} sum={}\n",
                h, count[c], mn[c], mx[c], sum[c]
            ));
        } else {
            out.push_str(&format!(
                "{}: text count={} maxlen={}\n",
                h, count[c], maxlen[c]
            ));
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
