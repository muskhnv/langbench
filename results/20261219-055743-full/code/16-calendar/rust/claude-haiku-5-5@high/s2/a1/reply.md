```rust
use std::collections::BTreeSet;
use std::io::{self, Read, Write};

fn leap(y: i64) -> bool {
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

fn mlen(y: i64, m: i64) -> i64 {
    match m {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if leap(y) {
                29
            } else {
                28
            }
        }
        _ => 0,
    }
}

// Day number: 0001-01-01 is 0 (a Monday). weekday = n % 7 with 0 = Monday.
fn to_days(y: i64, m: i64, d: i64) -> i64 {
    let py = y - 1;
    let mut n = py * 365 + py / 4 - py / 100 + py / 400;
    for mm in 1..m {
        n += mlen(y, mm);
    }
    n + d - 1
}

fn from_days(n0: i64) -> (i64, i64, i64) {
    let mut n = n0;
    let mut y = 1;
    loop {
        let yl = if leap(y) { 366 } else { 365 };
        if n < yl {
            break;
        }
        n -= yl;
        y += 1;
    }
    let mut m = 1;
    loop {
        let ml = mlen(y, m);
        if n < ml {
            break;
        }
        n -= ml;
        m += 1;
    }
    (y, m, n + 1)
}

fn weeks(y: i64) -> i64 {
    let w = to_days(y, 1, 1) % 7;
    if w == 3 || (leap(y) && w == 2) {
        53
    } else {
        52
    }
}

fn all_digits(b: &[u8]) -> bool {
    b.iter().all(|c| c.is_ascii_digit())
}

fn val(b: &[u8]) -> i64 {
    b.iter().fold(0i64, |acc, c| acc * 10 + (c - b'0') as i64)
}

fn parse_date(t: &[u8]) -> Option<(i64, i64, i64)> {
    if t.len() != 10 || t[4] != b'-' || t[7] != b'-' {
        return None;
    }
    if !all_digits(&t[0..4]) || !all_digits(&t[5..7]) || !all_digits(&t[8..10]) {
        return None;
    }
    let y = val(&t[0..4]);
    let m = val(&t[5..7]);
    let d = val(&t[8..10]);
    if y < 1 || y > 9999 || m < 1 || m > 12 {
        return None;
    }
    if d < 1 || d > mlen(y, m) {
        return None;
    }
    Some((y, m, d))
}

fn parse_month(t: &[u8]) -> Option<(i64, i64)> {
    if t.len() != 7 || t[4] != b'-' {
        return None;
    }
    if !all_digits(&t[0..4]) || !all_digits(&t[5..7]) {
        return None;
    }
    let y = val(&t[0..4]);
    let m = val(&t[5..7]);
    if y < 1 || y > 9999 || m < 1 || m > 12 {
        return None;
    }
    Some((y, m))
}

fn parse_week(t: &[u8]) -> Option<(i64, i64, i64)> {
    if t.len() != 10 || t[4] != b'-' || t[5] != b'W' || t[8] != b'-' {
        return None;
    }
    if !all_digits(&t[0..4]) || !all_digits(&t[6..8]) || !all_digits(&t[9..10]) {
        return None;
    }
    let y = val(&t[0..4]);
    let w = val(&t[6..8]);
    let d = val(&t[9..10]);
    if y < 1 || y > 9999 {
        return None;
    }
    if d < 1 || d > 7 {
        return None;
    }
    if w < 1 || w > weeks(y) {
        return None;
    }
    Some((y, w, d))
}

// Returns Ok(value) or Err(()) if malformed
fn parse_num(t: &[u8]) -> Option<i64> {
    let (neg, rest) = if !t.is_empty() && t[0] == b'-' {
        (true, &t[1..])
    } else {
        (false, t)
    };
    if rest.is_empty() || rest.len() > 7 || !all_digits(rest) {
        return None;
    }
    let v = val(rest);
    Some(if neg { -v } else { v })
}

fn parse_count(t: &[u8]) -> Option<i64> {
    match t {
        b"1" => Some(1),
        b"2" => Some(2),
        b"3" => Some(3),
        b"4" => Some(4),
        b"5" => Some(5),
        b"-1" => Some(-1),
        b"-2" => Some(-2),
        b"-3" => Some(-3),
        b"-4" => Some(-4),
        b"-5" => Some(-5),
        _ => None,
    }
}

fn parse_wd(t: &[u8]) -> Option<i64> {
    match t {
        b"Mon" => Some(0),
        b"Tue" => Some(1),
        b"Wed" => Some(2),
        b"Thu" => Some(3),
        b"Fri" => Some(4),
        b"Sat" => Some(5),
        b"Sun" => Some(6),
        _ => None,
    }
}

fn fmt_date(y: i64, m: i64, d: i64) -> String {
    format!("{:04}-{:02}-{:02}", y, m, d)
}

fn wd_upto(x: i64) -> i64 {
    let q = x.div_euclid(7);
    let r = x.rem_euclid(7);
    q * 5 + r.min(5)
}

const INVALID: &str = "ERROR invalid date";
const BAD_NUM: &str = "ERROR bad number";
const BAD_WD: &str = "ERROR bad weekday";
const OUT: &str = "ERROR out of range";

fn process(toks: &[&[u8]], holidays: &mut BTreeSet<i64>, max_day: i64) -> String {
    let cmd = toks[0];
    let args = &toks[1..];
    let expected = match cmd {
        b"valid" => 1,
        b"weekday" => 1,
        b"add" => 2,
        b"diff" => 2,
        b"addmonths" => 2,
        b"isoweek" => 1,
        b"fromiso" => 1,
        b"nth" => 3,
        b"workdays" => 2,
        b"holiday" => 1,
        _ => return "ERROR bad query".to_string(),
    };
    if args.len() != expected {
        return "ERROR bad query".to_string();
    }
    let names = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ];
    match cmd {
        b"valid" => {
            if parse_date(args[0]).is_some() {
                "YES".to_string()
            } else {
                "NO".to_string()
            }
        }
        b"weekday" => match parse_date(args[0]) {
            None => INVALID.to_string(),
            Some((y, m, d)) => {
                let n = to_days(y, m, d);
                names[(n % 7) as usize].to_string()
            }
        },
        b"add" => {
            let dt = match parse_date(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let k = match parse_num(args[1]) {
                None => return BAD_NUM.to_string(),
                Some(x) => x,
            };
            let r = to_days(dt.0, dt.1, dt.2) + k;
            if r < 0 || r > max_day {
                return OUT.to_string();
            }
            let (y, m, d) = from_days(r);
            fmt_date(y, m, d)
        }
        b"diff" => {
            let d1 = match parse_date(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let d2 = match parse_date(args[1]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let n1 = to_days(d1.0, d1.1, d1.2);
            let n2 = to_days(d2.0, d2.1, d2.2);
            format!("{}", n2 - n1)
        }
        b"addmonths" => {
            let dt = match parse_date(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let k = match parse_num(args[1]) {
                None => return BAD_NUM.to_string(),
                Some(x) => x,
            };
            let total = dt.0 * 12 + (dt.1 - 1) + k;
            let ny = total.div_euclid(12);
            let nm = total.rem_euclid(12) + 1;
            if ny < 1 || ny > 9999 {
                return OUT.to_string();
            }
            let nd = dt.2.min(mlen(ny, nm));
            fmt_date(ny, nm, nd)
        }
        b"isoweek" => {
            let dt = match parse_date(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let n = to_days(dt.0, dt.1, dt.2);
            let wd = n % 7;
            let t_day = n - wd + 3;
            let (ty, _, _) = from_days(t_day);
            let t = t_day - to_days(ty, 1, 1) + 1;
            let wk = 1 + (t - 1) / 7;
            format!("{:04}-W{:02}-{}", ty, wk, wd + 1)
        }
        b"fromiso" => {
            let (y, w, dd) = match parse_week(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let n4 = to_days(y, 1, 4);
            let mon1 = n4 - n4 % 7;
            let r = mon1 + 7 * (w - 1) + (dd - 1);
            if r < 0 || r > max_day {
                return OUT.to_string();
            }
            let (yy, mm, d) = from_days(r);
            fmt_date(yy, mm, d)
        }
        b"nth" => {
            let k = match parse_count(args[0]) {
                None => return BAD_NUM.to_string(),
                Some(x) => x,
            };
            let wdt = match parse_wd(args[1]) {
                None => return BAD_WD.to_string(),
                Some(x) => x,
            };
            let (y, m) = match parse_month(args[2]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let n1 = to_days(y, m, 1);
            let wd1 = n1 % 7;
            let monlen = mlen(y, m);
            if k > 0 {
                let offset = (wdt - wd1).rem_euclid(7);
                let day = 1 + offset + 7 * (k - 1);
                if day > monlen {
                    "NONE".to_string()
                } else {
                    fmt_date(y, m, day)
                }
            } else {
                let kk = -k;
                let wdl = (wd1 + monlen - 1) % 7;
                let back = (wdl - wdt).rem_euclid(7);
                let last = monlen - back;
                let day = last - 7 * (kk - 1);
                if day < 1 {
                    "NONE".to_string()
                } else {
                    fmt_date(y, m, day)
                }
            }
        }
        b"workdays" => {
            let d1 = match parse_date(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let d2 = match parse_date(args[1]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let n1 = to_days(d1.0, d1.1, d1.2);
            let n2 = to_days(d2.0, d2.1, d2.2);
            let a = n1.min(n2);
            let b = n1.max(n2);
            let mut count = wd_upto(b + 1) - wd_upto(a);
            for &h in holidays.range(a..=b) {
                if h % 7 < 5 {
                    count -= 1;
                }
            }
            format!("{}", count)
        }
        b"holiday" => {
            let dt = match parse_date(args[0]) {
                None => return INVALID.to_string(),
                Some(x) => x,
            };
            let n = to_days(dt.0, dt.1, dt.2);
            holidays.insert(n);
            "OK".to_string()
        }
        _ => "ERROR bad query".to_string(),
    }
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let max_day = to_days(9999, 12, 31);
    let mut holidays: BTreeSet<i64> = BTreeSet::new();
    let mut out = String::new();

    for line in input.split(|&c| c == b'\n') {
        let toks: Vec<&[u8]> = line
            .split(|&c| c == b' ' || c == b'\t' || c == b'\r')
            .filter(|s| !s.is_empty())
            .collect();
        if toks.is_empty() {
            continue;
        }
        let res = process(&toks, &mut holidays, max_day);
        out.push_str(&res);
        out.push('\n');
    }

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}
```