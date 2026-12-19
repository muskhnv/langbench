use std::fmt::Write as _;
use std::io::{self, Read, Write};

/// Splits CSV bytes into records of unquoted field values.
fn parse(data: &[u8]) -> Vec<Vec<Vec<u8>>> {
    let n = data.len();
    let mut records = Vec::new();
    let mut rec: Vec<Vec<u8>> = Vec::new();
    let mut i = 0;
    while i < n {
        let value = if data[i] == b'"' {
            i += 1;
            let mut buf = Vec::new();
            loop {
                if data[i] == b'"' {
                    if data.get(i + 1) == Some(&b'"') {
                        buf.push(b'"');
                        i += 2;
                    } else {
                        i += 1;
                        break;
                    }
                } else {
                    buf.push(data[i]);
                    i += 1;
                }
            }
            buf
        } else {
            let start = i;
            while i < n && data[i] != b',' && data[i] != b'\n' {
                i += 1;
            }
            data[start..i].to_vec()
        };
        rec.push(value);
        if i >= n {
            break;
        }
        if data[i] == b',' {
            i += 1;
            if i == n {
                rec.push(Vec::new()); // trailing comma at EOF: one more empty field
            }
            continue;
        }
        records.push(std::mem::take(&mut rec)); // newline ends the record
        i += 1;
    }
    if !rec.is_empty() {
        records.push(rec);
    }
    records
}

/// Parses `^-?[0-9]+$`; values are within ±10^12 so i64 never overflows
/// (leading zeros keep the accumulator small).
fn parse_int(v: &[u8]) -> Option<i64> {
    let (neg, digits) = match v.strip_prefix(b"-") {
        Some(rest) => (true, rest),
        None => (false, v),
    };
    if digits.is_empty() || !digits.iter().all(u8::is_ascii_digit) {
        return None;
    }
    let mag = digits.iter().fold(0i64, |acc, &d| acc * 10 + i64::from(d - b'0'));
    Some(if neg { -mag } else { mag })
}

#[derive(Default)]
struct ColumnStats {
    count: usize,
    all_int: bool,
    min: i64,
    max: i64,
    sum: i64,
    maxlen: usize,
}

impl ColumnStats {
    fn add(&mut self, v: &[u8]) {
        if v.is_empty() {
            return;
        }
        self.maxlen = self.maxlen.max(v.len());
        if self.count == 0 {
            self.all_int = true;
            self.min = i64::MAX;
            self.max = i64::MIN;
        }
        self.count += 1;
        if self.all_int {
            match parse_int(v) {
                Some(x) => {
                    self.min = self.min.min(x);
                    self.max = self.max.max(x);
                    self.sum += x;
                }
                None => self.all_int = false,
            }
        }
    }
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let records = parse(&data);
    let (header, rows) = records.split_first().unwrap();

    let mut stats: Vec<ColumnStats> = header.iter().map(|_| ColumnStats::default()).collect();
    for row in rows {
        for (s, v) in stats.iter_mut().zip(row) {
            s.add(v);
        }
    }

    let mut out = String::new();
    for (name, s) in header.iter().zip(&stats) {
        let name = String::from_utf8_lossy(name);
        if s.count == 0 {
            writeln!(out, "{name}: empty").unwrap();
        } else if s.all_int {
            writeln!(out, "{name}: int count={} min={} max={} sum={}", s.count, s.min, s.max, s.sum)
                .unwrap();
        } else {
            writeln!(out, "{name}: text count={} maxlen={}", s.count, s.maxlen).unwrap();
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
