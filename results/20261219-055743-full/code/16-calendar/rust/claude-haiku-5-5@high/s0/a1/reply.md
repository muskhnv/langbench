```rust
use std::collections::BTreeSet;
use std::io::{self, Read, Write};

type E = &'static str;

const E_QUERY: E = "ERROR bad query";
const E_DATE: E = "ERROR invalid date";
const E_NUM: E = "ERROR bad number";
const E_WD: E = "ERROR bad weekday";
const E_RANGE: E = "ERROR out of range";

const NAMES: [&str; 7] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
];

fn leap(y: i64) -> bool {
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

fn dim(y: i64, m: i64) -> i64 {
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

// Days since 0001-01-01 (which is day 0, a Monday).
fn to_days(y: i64, m: i64, d: i64) -> i64 {
    let py = y - 1;
    let mut days = py * 365 + py / 4 - py / 100 + py / 400;
    for mm in 1..m {
        days += dim(y, mm);
    }
    days + d - 1
}

fn from_days(n: i64) -> (i64, i64, i64) {
    let mut n = n;
    let mut y = 1;
    loop {
        let len = if leap(y) { 366 } else { 365 };
        if n >= len {
            n -= len;
            y += 1;
        } else {
            break;
        }
    }
    for m in 1..=12 {
        let dd = dim(y, m);
        if n >= dd {
            n -= dd;
        } else {
            return (y, m, n + 1);
        }
    }
    (y, 12, 31)
}

fn fmt_date(n: i64) -> String {
    let (y, m, d) = from_days(n);
    format!("{:04}-{:02}-{:02}", y, m, d)
}

fn weeks(y: i64) -> i64 {
    let jan1 = to_days(y, 1, 1).rem_euclid(7);
    if jan1 == 3 || (leap(y) && jan1 == 2) {
        53
    } else {
        52
    }
}

fn max_day() -> i64 {
    to_days(9999, 12, 31)
}

fn check_range(r: i64) -> Result<i64, E> {
    if r < 0 || r > max_day() {
        Err(E_RANGE)
    } else {
        Ok(r)
    }
}

fn digits(b: &[u8]) -> Option<i64> {
    if b.is_empty() {
        return None;
    }
    let mut v: i64 = 0;
    for &c in b {
        if !c.is_ascii_digit() {
            return None;
        }
        v = v * 10 + (c - b'0') as i64;
    }
    Some(v)
}

fn parse_date(s: &str) -> Option<(i64, i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' {
        return None;
    }
    let y = digits(&b[0..4])?;
    let m = digits(&b[5..7])?;
    let d = digits(&b[8..10])?;
    if y < 1 || m < 1 || m > 12 {
        return None;
    }
    if d < 1 || d > dim(y, m) {
        return None;
    }
    Some((y, m, d))
}

fn parse_month(s: &str) -> Option<(i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 7 || b[4] != b'-' {
        return None;
    }
    let y = digits(&b[0..4])?;
    let m = digits(&b[5..7])?;
    if y < 1 || m < 1 || m > 12 {
        return None;
    }
    Some((y, m))
}

fn parse_isow(s: &str) -> Option<(i64, i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[5] != b'W' || b[8] != b'-' {
        return None;
    }
    let y = digits(&b[0..4])?;
    let w = digits(&b[6..8])?;
    let d = digits(&b[9..10])?;
    if y < 1 {
        return None;
    }
    if w < 1 || w > weeks(y) {
        return None;
    }
    if d < 1 || d > 7 {
        return None;
    }
    Some((y, w, d))
}

fn parse_num(s: &str) -> Option<i64> {
    let (neg, body) = if let Some(rest) = s.strip_prefix('-') {
        (true, rest)
    } else {
        (false, s)
    };
    if body.is_empty() || body.len() > 7 {
        return None;
    }
    let v = digits(body.as_bytes())?;
    Some(if neg { -v } else { v })
}

fn parse_count(s: &str) -> Option<i64> {
    match s {
        "1" => Some(1),
        "2" => Some(2),
        "3" => Some(3),
        "4" => Some(4),
        "5" => Some(5),
        "-1" => Some(-1),
        "-2" => Some(-2),
        "-3" => Some(-3),
        "-4" => Some(-4),
        "-5" => Some(-5),
        _ => None,
    }
}

fn parse_wd(s: &str) -> Option<i64> {
    match s {
        "Mon" => Some(0),
        "Tue" => Some(1),
        "Wed" => Some(2),
        "Thu" => Some(3),
        "Fri" => Some(4),
        "Sat" => Some(5),
        "Sun" => Some(6),
        _ => None,
    }
}

fn arg_date(s: &str) -> Result<i64, E> {
    match parse_date(s) {
        Some((y, m, d)) => Ok(to_days(y, m, d)),
        None => Err(E_DATE),
    }
}

fn arg_num(s: &str) -> Result<i64, E> {
    parse_num(s).ok_or(E_NUM)
}

fn arg_count(s: &str) -> Result<i64, E> {
    parse_count(s).ok_or(E_NUM)
}

fn arg_wd(s: &str) -> Result<i64, E> {
    parse_wd(s).ok_or(E_WD)
}

fn prefix_weekdays(x: i64) -> i64 {
    (x / 7) * 5 + std::cmp::min(x % 7, 5)
}

fn process(tk: &[&str], hol: &mut BTreeSet<i64>) -> Result<String, E> {
    let cmd = tk[0];
    let a = &tk[1..];
    let want = match cmd {
        "valid" => 1,
        "weekday" => 1,
        "add" => 2,
        "diff" => 2,
        "addmonths" => 2,
        "isoweek" => 1,
        "fromiso" => 1,
        "nth" => 3,
        "workdays" => 2,
        "holiday" => 1,
        _ => return Err(E_QUERY),
    };
    if a.len() != want {
        return Err(E_QUERY);
    }
    match cmd {
        "valid" => Ok(if parse_date(a[0]).is_some() {
            "YES".to_string()
        } else {
            "NO".to_string()
        }),
        "weekday" => {
            let n = arg_date(a[0])?;
            Ok(NAMES[n.rem_euclid(7) as usize].to_string())
        }
        "add" => {
            let n = arg_date(a[0])?;
            let k = arg_num(a[1])?;
            let r = check_range(n + k)?;
            Ok(fmt_date(r))
        }
        "diff" => {
            let d1 = arg_date(a[0])?;
            let d2 = arg_date(a[1])?;
            Ok((d2 - d1).to_string())
        }
        "addmonths" => {
            let (y, m, dd) = parse_date(a[0]).ok_or(E_DATE)?;
            let n = arg_num(a[1])?;
            let total = y * 12 + (m - 1) + n;
            let ty = total.div_euclid(12);
            let tm = total.rem_euclid(12) + 1;
            if ty < 1 || ty > 9999 {
                return Err(E_RANGE);
            }
            let td = std::cmp::min(dd, dim(ty, tm));
            Ok(fmt_date(to_days(ty, tm, td)))
        }
        "isoweek" => {
            let n = arg_date(a[0])?;
            let wd = n.rem_euclid(7);
            let t = n - wd + 3;
            let (ty, _, _) = from_days(t);
            let tdoy = t - to_days(ty, 1, 1) + 1;
            let week = 1 + (tdoy - 1) / 7;
            Ok(format!("{:04}-W{:02}-{}", ty, week, wd + 1))
        }
        "fromiso" => {
            let (y, w, d) = parse_isow(a[0]).ok_or(E_DATE)?;
            let jan4 = to_days(y, 1, 4);
            let wd4 = jan4.rem_euclid(7);
            let m1 = jan4 - wd4;
            let n = m1 + 7 * (w - 1) + (d - 1);
            let r = check_range(n)?;
            Ok(fmt_date(r))
        }
        "nth" => {
            let k = arg_count(a[0])?;
            let t = arg_wd(a[1])?;
            let (y, m) = parse_month(a[2]).ok_or(E_DATE)?;
            let d1 = to_days(y, m, 1);
            let wd1 = d1.rem_euclid(7);
            let dm = dim(y, m);
            if k > 0 {
                let off = (t - wd1).rem_euclid(7);
                let day = 1 + off + 7 * (k - 1);
                if day > dm {
                    Ok("NONE".to_string())
                } else {
                    Ok(fmt_date(to_days(y, m, day)))
                }
            } else {
                let kk = -k;
                let wdl = (wd1 + dm - 1).rem_euclid(7);
                let off = (wdl - t).rem_euclid(7);
                let day = dm - off - 7 * (kk - 1);
                if day < 1 {
                    Ok("NONE".to_string())
                } else {
                    Ok(fmt_date(to_days(y, m, day)))
                }
            }
        }
        "workdays" => {
            let n1 = arg_date(a[0])?;
            let n2 = arg_date(a[1])?;
            let lo = std::cmp::min(n1, n2);
            let hi = std::cmp::max(n1, n2);
            let mut cnt = prefix_weekdays(hi + 1) - prefix_weekdays(lo);
            for &h in hol.range(lo..=hi) {
                if h.rem_euclid(7) < 5 {
                    cnt -= 1;
                }
            }
            Ok(cnt.to_string())
        }
        "holiday" => {
            let n = arg_date(a[0])?;
            hol.insert(n);
            Ok("OK".to_string())
        }
        _ => Err(E_QUERY),
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut out = String::new();
    let mut hol: BTreeSet<i64> = BTreeSet::new();
    for line in input.lines() {
        let tokens: Vec<&str> = line
            .split(|c: char| c == ' ' || c == '\t')
            .filter(|t| !t.is_empty())
            .collect();
        if tokens.is_empty() {
            continue;
        }
        match process(&tokens, &mut hol) {
            Ok(s) => out.push_str(&s),
            Err(e) => out.push_str(e),
        }
        out.push('\n');
    }
    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}
```