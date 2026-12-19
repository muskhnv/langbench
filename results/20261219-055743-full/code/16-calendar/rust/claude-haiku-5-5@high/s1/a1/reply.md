```rust
use std::collections::BTreeSet;
use std::io::{self, Read, Write};

const INV: &str = "ERROR invalid date";
const BADNUM: &str = "ERROR bad number";
const BADWD: &str = "ERROR bad weekday";
const OOR: &str = "ERROR out of range";
const BADQ: &str = "ERROR bad query";

const NAMES: [&str; 7] = [
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
];
const SHORT: [&str; 7] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

fn leap(y: i64) -> bool {
    y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)
}

fn mlen(y: i64, m: i64) -> i64 {
    match m {
        2 => {
            if leap(y) {
                29
            } else {
                28
            }
        }
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}

// number of days before January 1 of year y (0 = 0001-01-01)
fn dby(y: i64) -> i64 {
    let p = y - 1;
    p * 365 + p / 4 - p / 100 + p / 400
}

fn total_days() -> i64 {
    dby(10000)
}

fn to_idx(y: i64, m: i64, d: i64) -> i64 {
    let mut r = dby(y);
    for k in 1..m {
        r += mlen(y, k);
    }
    r + d - 1
}

fn from_idx(idx: i64) -> (i64, i64, i64) {
    let mut lo = 1i64;
    let mut hi = 9999i64;
    while lo < hi {
        let mid = (lo + hi + 1) / 2;
        if dby(mid) <= idx {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    let mut doy = idx - dby(lo);
    let mut m = 1i64;
    loop {
        let ml = mlen(lo, m);
        if doy < ml {
            break;
        }
        doy -= ml;
        m += 1;
    }
    (lo, m, doy + 1)
}

fn fmt_date(idx: i64) -> String {
    let (y, m, d) = from_idx(idx);
    format!("{:04}-{:02}-{:02}", y, m, d)
}

fn weeks(y: i64) -> i64 {
    let p = dby(y).rem_euclid(7);
    if p == 3 || (leap(y) && p == 2) {
        53
    } else {
        52
    }
}

fn dig(s: &[u8]) -> bool {
    !s.is_empty() && s.iter().all(|c| c.is_ascii_digit())
}

fn pn(s: &[u8]) -> i64 {
    s.iter().fold(0i64, |acc, &c| acc * 10 + (c - b'0') as i64)
}

fn pdate(s: &str) -> Result<i64, &'static str> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' {
        return Err(INV);
    }
    if !dig(&b[0..4]) || !dig(&b[5..7]) || !dig(&b[8..10]) {
        return Err(INV);
    }
    let y = pn(&b[0..4]);
    let m = pn(&b[5..7]);
    let d = pn(&b[8..10]);
    if !(1..=9999).contains(&y) || !(1..=12).contains(&m) || d < 1 || d > mlen(y, m) {
        return Err(INV);
    }
    Ok(to_idx(y, m, d))
}

fn pmonth(s: &str) -> Result<(i64, i64), &'static str> {
    let b = s.as_bytes();
    if b.len() != 7 || b[4] != b'-' {
        return Err(INV);
    }
    if !dig(&b[0..4]) || !dig(&b[5..7]) {
        return Err(INV);
    }
    let y = pn(&b[0..4]);
    let m = pn(&b[5..7]);
    if !(1..=9999).contains(&y) || !(1..=12).contains(&m) {
        return Err(INV);
    }
    Ok((y, m))
}

fn piso(s: &str) -> Result<(i64, i64, i64), &'static str> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[5] != b'W' || b[8] != b'-' {
        return Err(INV);
    }
    if !dig(&b[0..4]) || !dig(&b[6..8]) || !dig(&b[9..10]) {
        return Err(INV);
    }
    let y = pn(&b[0..4]);
    let w = pn(&b[6..8]);
    let d = pn(&b[9..10]);
    if !(1..=9999).contains(&y) {
        return Err(INV);
    }
    if !(1..=7).contains(&d) || w < 1 || w > weeks(y) {
        return Err(INV);
    }
    Ok((y, w, d))
}

fn pnum(s: &str) -> Result<i64, &'static str> {
    let b = s.as_bytes();
    let (neg, body) = if !b.is_empty() && b[0] == b'-' {
        (true, &b[1..])
    } else {
        (false, b)
    };
    if body.is_empty() || body.len() > 7 || !dig(body) {
        return Err(BADNUM);
    }
    let v = pn(body);
    Ok(if neg { -v } else { v })
}

fn pcount(s: &str) -> Result<i64, &'static str> {
    match s {
        "1" => Ok(1),
        "2" => Ok(2),
        "3" => Ok(3),
        "4" => Ok(4),
        "5" => Ok(5),
        "-1" => Ok(-1),
        "-2" => Ok(-2),
        "-3" => Ok(-3),
        "-4" => Ok(-4),
        "-5" => Ok(-5),
        _ => Err(BADNUM),
    }
}

fn pwd(s: &str) -> Result<i64, &'static str> {
    match SHORT.iter().position(|&x| x == s) {
        Some(p) => Ok(p as i64),
        None => Err(BADWD),
    }
}

fn f(n: i64) -> i64 {
    (n / 7) * 5 + std::cmp::min(n % 7, 5)
}

fn run(t: &[&str], hol: &mut BTreeSet<i64>) -> Result<String, &'static str> {
    let cmd = t[0];
    let args = &t[1..];
    let expected = match cmd {
        "valid" | "weekday" | "isoweek" | "fromiso" | "holiday" => 1,
        "add" | "diff" | "addmonths" | "workdays" => 2,
        "nth" => 3,
        _ => return Err(BADQ),
    };
    if args.len() != expected {
        return Err(BADQ);
    }
    match cmd {
        "valid" => {
            let ok = pdate(args[0]).is_ok();
            Ok(if ok { "YES" } else { "NO" }.to_string())
        }
        "weekday" => {
            let idx = pdate(args[0])?;
            Ok(NAMES[idx.rem_euclid(7) as usize].to_string())
        }
        "add" => {
            let idx = pdate(args[0])?;
            let n = pnum(args[1])?;
            let r = idx + n;
            if r < 0 || r >= total_days() {
                return Err(OOR);
            }
            Ok(fmt_date(r))
        }
        "diff" => {
            let i1 = pdate(args[0])?;
            let i2 = pdate(args[1])?;
            Ok((i2 - i1).to_string())
        }
        "addmonths" => {
            let idx = pdate(args[0])?;
            let n = pnum(args[1])?;
            let (y, m, d) = from_idx(idx);
            let total = y * 12 + (m - 1) + n;
            let ny = total.div_euclid(12);
            let nm = total.rem_euclid(12) + 1;
            if ny < 1 || ny > 9999 {
                return Err(OOR);
            }
            let nd = std::cmp::min(d, mlen(ny, nm));
            Ok(format!("{:04}-{:02}-{:02}", ny, nm, nd))
        }
        "isoweek" => {
            let idx = pdate(args[0])?;
            let w = idx.rem_euclid(7);
            let th = idx - w + 3;
            let (ty, _, _) = from_idx(th);
            let t = th - dby(ty) + 1;
            let week = 1 + (t - 1) / 7;
            Ok(format!("{:04}-W{:02}-{}", ty, week, w + 1))
        }
        "fromiso" => {
            let (y, ww, d) = piso(args[0])?;
            let jan4 = dby(y) + 3;
            let wd = jan4.rem_euclid(7);
            let monday1 = jan4 - wd;
            let target = monday1 + (ww - 1) * 7 + (d - 1);
            if target < 0 || target >= total_days() {
                return Err(OOR);
            }
            Ok(fmt_date(target))
        }
        "nth" => {
            let k = pcount(args[0])?;
            let wd = pwd(args[1])?;
            let (y, m) = pmonth(args[2])?;
            let ml = mlen(y, m);
            let first = to_idx(y, m, 1);
            let w0 = first.rem_euclid(7);
            if k > 0 {
                let first_occ = 1 + (wd - w0).rem_euclid(7);
                let day = first_occ + 7 * (k - 1);
                if day > ml {
                    Ok("NONE".to_string())
                } else {
                    Ok(format!("{:04}-{:02}-{:02}", y, m, day))
                }
            } else {
                let wl = to_idx(y, m, ml).rem_euclid(7);
                let last_occ = ml - (wl - wd).rem_euclid(7);
                let day = last_occ - 7 * ((-k) - 1);
                if day < 1 {
                    Ok("NONE".to_string())
                } else {
                    Ok(format!("{:04}-{:02}-{:02}", y, m, day))
                }
            }
        }
        "workdays" => {
            let i1 = pdate(args[0])?;
            let i2 = pdate(args[1])?;
            let lo = std::cmp::min(i1, i2);
            let hi = std::cmp::max(i1, i2);
            let mut cnt = f(hi + 1) - f(lo);
            for &h in hol.range(lo..=hi) {
                if h.rem_euclid(7) < 5 {
                    cnt -= 1;
                }
            }
            Ok(cnt.to_string())
        }
        "holiday" => {
            let idx = pdate(args[0])?;
            hol.insert(idx);
            Ok("OK".to_string())
        }
        _ => Err(BADQ),
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut out = String::new();
    let mut hol: BTreeSet<i64> = BTreeSet::new();
    for line in input.split('\n') {
        let toks: Vec<&str> = line
            .split(|c: char| c == ' ' || c == '\t')
            .filter(|s| !s.is_empty())
            .collect();
        if toks.is_empty() {
            continue;
        }
        let res = match run(&toks, &mut hol) {
            Ok(s) => s,
            Err(e) => e.to_string(),
        };
        out.push_str(&res);
        out.push('\n');
    }
    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}
```