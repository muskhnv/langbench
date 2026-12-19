The program converts every date to a day number, where 0 is 0001-01-01. That day is a Monday, so the weekday is simply the day number mod 7, with 0 meaning Monday. All queries then reduce to arithmetic on day numbers, with no day-by-day stepping.

- **Day number ↔ date:**
  - **Date → day number:** count the days in all earlier years with the leap-year formula, then add the days of the earlier months of the current year, then the day of the month.
  - **Day number → date:** use Hinnant's `civil_from_days` algorithm, shifted so it counts from 0001-01-01.
- **`add`:** add N to the day number. If the result is below 0 or above the day number of 9999-12-31, print `ERROR out of range`.
- **`diff`:** print the second day number minus the first.
- **`addmonths`:**
  - Compute `y*12 + (m-1) + N`, then split it with Euclidean division to get the target year and month.
  - If the target year is outside 0001–9999, print `ERROR out of range`.
  - Otherwise use the original day, clamped to the length of the target month.
- **`isoweek`:**
  - Find the Thursday of the week: day − weekday + 3.
  - Its calendar year is the ISO year.
  - Its day of the year gives the week number `1 + (t-1)/7`.
- **`fromiso`:**
  - Week 1 starts on the Monday of the week that contains January 4.
  - The result is that Monday + (w−1)·7 + (d−1), checked against the supported range.
  - A year has 53 weeks if January 1 is a Thursday, or if it is a leap year and January 1 is a Wednesday.
- **`nth`:**
  - For a positive K, start from the first weekday-match in the month and add (K−1) weeks.
  - For a negative K, start from the last match and go back (|K|−1) weeks.
  - If the result falls outside the month, print `NONE`.
- **`workdays`:**
  - The number of Mon–Fri days in `[0, n)` is `(n/7)*5 + min(n%7, 5)`.
  - Take the difference of that count at both ends of the range.
  - Subtract the holidays inside the range. Holidays are kept in a `BTreeSet`, and only those that fall on Mon–Fri are stored.
- **Validation:** checks run in the required order. First the command name and argument count, then each argument from left to right, then the range check on the result.

```rust
use std::collections::BTreeSet;
use std::io::{self, Read, Write};

fn is_leap(y: i64) -> bool { (y % 4 == 0 && y % 100 != 0) || y % 400 == 0 }
fn mlen(y: i64, m: i64) -> i64 {
    match m { 1|3|5|7|8|10|12 => 31, 4|6|9|11 => 30, _ => if is_leap(y) {29} else {28} }
}
fn days(y: i64, m: i64, d: i64) -> i64 {
    let p = y - 1;
    let mut r = 365 * p + p / 4 - p / 100 + p / 400;
    for mm in 1..m { r += mlen(y, mm); }
    r + d - 1
}
fn civil(n: i64) -> (i64, i64, i64) {
    // Hinnant, z = days since 1970-01-01
    let z = n - 719162 + 719468;
    let era = z.div_euclid(146097);
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (if m <= 2 { y + 1 } else { y }, m, d)
}
fn fmt(n: i64) -> String { let (y, m, d) = civil(n); format!("{:04}-{:02}-{:02}", y, m, d) }
fn dig(b: &[u8]) -> Option<i64> {
    let mut v = 0i64;
    for &c in b { if !c.is_ascii_digit() { return None; } v = v * 10 + (c - b'0') as i64; }
    Some(v)
}
fn parse_date(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' { return None; }
    let y = dig(&b[0..4])?; let m = dig(&b[5..7])?; let d = dig(&b[8..10])?;
    if y < 1 || m < 1 || m > 12 || d < 1 || d > mlen(y, m) { return None; }
    Some(days(y, m, d))
}
fn parse_month(s: &str) -> Option<(i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 7 || b[4] != b'-' { return None; }
    let y = dig(&b[0..4])?; let m = dig(&b[5..7])?;
    if y < 1 || m < 1 || m > 12 { return None; }
    Some((y, m))
}
fn weeks(y: i64) -> i64 {
    let w = days(y, 1, 1) % 7;
    if w == 3 || (is_leap(y) && w == 2) { 53 } else { 52 }
}
fn parse_iso(s: &str) -> Option<(i64, i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[5] != b'W' || b[8] != b'-' { return None; }
    let y = dig(&b[0..4])?; let w = dig(&b[6..8])?; let d = dig(&b[9..10])?;
    if y < 1 || d < 1 || d > 7 || w < 1 || w > weeks(y) { return None; }
    Some((y, w, d))
}
fn parse_num(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let (neg, rest) = if !b.is_empty() && b[0] == b'-' { (true, &b[1..]) } else { (false, b) };
    if rest.is_empty() || rest.len() > 7 { return None; }
    let v = dig(rest)?;
    Some(if neg { -v } else { v })
}
fn parse_k(s: &str) -> Option<i64> {
    match s { "1"|"2"|"3"|"4"|"5"|"-1"|"-2"|"-3"|"-4"|"-5" => s.parse().ok(), _ => None }
}
fn parse_wd(s: &str) -> Option<i64> {
    ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].iter().position(|&x| x == s).map(|p| p as i64)
}
fn wcount(n: i64) -> i64 { (n / 7) * 5 + (n % 7).min(5) }

const NAMES: [&str; 7] = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];

fn main() {
    let mut inp = String::new();
    io::stdin().read_to_string(&mut inp).unwrap();
    let maxd = days(9999, 12, 31);
    let mut hol: BTreeSet<i64> = BTreeSet::new();
    let mut out = String::new();
    const ID: &str = "ERROR invalid date";
    const BN: &str = "ERROR bad number";
    const OR: &str = "ERROR out of range";
    for line in inp.split('\n') {
        let t: Vec<&str> = line.split(|c| c == ' ' || c == '\t').filter(|x| !x.is_empty()).collect();
        if t.is_empty() { continue; }
        let cmd = t[0];
        let nargs = t.len() - 1;
        let exp = match cmd {
            "valid"|"weekday"|"isoweek"|"fromiso"|"holiday" => 1,
            "add"|"diff"|"addmonths"|"workdays" => 2,
            "nth" => 3,
            _ => usize::MAX,
        };
        let res: String = if exp != nargs { "ERROR bad query".into() } else {
            match cmd {
                "valid" => if parse_date(t[1]).is_some() { "YES".into() } else { "NO".into() },
                "weekday" => match parse_date(t[1]) { None => ID.into(), Some(d) => NAMES[(d % 7) as usize].into() },
                "add" => match parse_date(t[1]) {
                    None => ID.into(),
                    Some(d) => match parse_num(t[2]) {
                        None => BN.into(),
                        Some(n) => { let r = d + n; if r < 0 || r > maxd { OR.into() } else { fmt(r) } }
                    }
                },
                "diff" => match (parse_date(t[1]), parse_date(t[2])) {
                    (Some(a), Some(b)) => format!("{}", b - a),
                    _ => ID.into(),
                },
                "addmonths" => match parse_date(t[1]) {
                    None => ID.into(),
                    Some(d) => match parse_num(t[2]) {
                        None => BN.into(),
                        Some(n) => {
                            let (y, m, dd) = civil(d);
                            let tot = y * 12 + (m - 1) + n;
                            let ty = tot.div_euclid(12); let tm = tot.rem_euclid(12) + 1;
                            if ty < 1 || ty > 9999 { OR.into() } else {
                                let nd = dd.min(mlen(ty, tm));
                                fmt(days(ty, tm, nd))
                            }
                        }
                    }
                },
                "isoweek" => match parse_date(t[1]) {
                    None => ID.into(),
                    Some(d) => {
                        let wd = d % 7;
                        let th = d - wd + 3;
                        let (y, _, _) = civil(th);
                        let doy = th - days(y, 1, 1) + 1;
                        format!("{:04}-W{:02}-{}", y, 1 + (doy - 1) / 7, wd + 1)
                    }
                },
                "fromiso" => match parse_iso(t[1]) {
                    None => ID.into(),
                    Some((y, w, d)) => {
                        let j4 = days(y, 1, 4);
                        let mon = j4 - j4 % 7;
                        let r = mon + (w - 1) * 7 + (d - 1);
                        if r < 0 || r > maxd { OR.into() } else { fmt(r) }
                    }
                },
                "nth" => match parse_k(t[1]) {
                    None => BN.into(),
                    Some(k) => match parse_wd(t[2]) {
                        None => "ERROR bad weekday".into(),
                        Some(wd) => match parse_month(t[3]) {
                            None => ID.into(),
                            Some((y, m)) => {
                                let len = mlen(y, m);
                                if k > 0 {
                                    let f = days(y, m, 1);
                                    let off = (wd - f % 7).rem_euclid(7);
                                    let day = 1 + off + (k - 1) * 7;
                                    if day > len { "NONE".into() } else { fmt(f + day - 1) }
                                } else {
                                    let f = days(y, m, 1);
                                    let l = f + len - 1;
                                    let off = (l % 7 - wd).rem_euclid(7);
                                    let day = len - off - (-k - 1) * 7;
                                    if day < 1 { "NONE".into() } else { fmt(f + day - 1) }
                                }
                            }
                        }
                    }
                },
                "workdays" => match (parse_date(t[1]), parse_date(t[2])) {
                    (Some(a), Some(b)) => {
                        let (lo, hi) = if a <= b { (a, b) } else { (b, a) };
                        let c = wcount(hi + 1) - wcount(lo) - hol.range(lo..=hi).count() as i64;
                        format!("{}", c)
                    }
                    _ => ID.into(),
                },
                "holiday" => match parse_date(t[1]) {
                    None => ID.into(),
                    Some(d) => { if d % 7 < 5 { hol.insert(d); } "OK".into() }
                },
                _ => "ERROR bad query".into(),
            }
        };
        out.push_str(&res);
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```