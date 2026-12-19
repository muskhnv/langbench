Each date is mapped to a day index, with 0001-01-01 as day 0. Every query then becomes arithmetic on that index.

- **Day index:** the days before year `y` are `(y-1)*365 + (y-1)/4 - (y-1)/100 + (y-1)/400`. Adding the days of the earlier months and `d-1` gives the index of `Y-M-d`.
- **Index back to a date:** estimate the year as `idx*400/146097 + 1`, correct it by at most a step or two, then walk the 12 months. Nothing steps day by day.
- **Weekday:** `idx % 7`, where 0 is Monday, because 0001-01-01 is a Monday.
- **`add` and `fromiso`:** these compute a target index and report `ERROR out of range` if it falls outside day 0 … the index of 9999-12-31.
- **`addmonths`:** months are counted as `y*12 + (m-1) + N`, split with Euclidean division, and the day is clamped to the target month's length. A target year outside 0001–9999 is out of range.
- **`isoweek`:** take the Thursday of the date's week, `idx - weekday + 3`. Its calendar year is the ISO year, and its day of year gives the week number.
- **`fromiso`:** find the Monday of the week containing January 4, then add `(w-1)*7 + (d-1)`. A year has 53 weeks if January 1 is a Thursday, or a Wednesday in a leap year.
- **`nth`:** for positive K, count forward from the first matching weekday of the month. For negative K, count back from the last matching weekday. If the result falls outside the month, print `NONE`.
- **`workdays`:** the number of Mon–Fri days in `[0, n)` is `(n/7)*5 + min(n%7, 5)`, so the count for a range is a difference of two such values. Holidays are stored in a sorted set, and only those falling on a weekday are kept. The holidays inside the range are counted and subtracted.
- **Error order:** the command name and argument count are checked first. Arguments are then validated left to right, and the range check comes last.

```rust
use std::io::{self, Read, Write};
use std::collections::BTreeSet;

fn is_leap(y: i64) -> bool { (y % 4 == 0 && y % 100 != 0) || y % 400 == 0 }
fn mlen(y: i64, m: i64) -> i64 {
    match m { 1|3|5|7|8|10|12 => 31, 4|6|9|11 => 30, _ => if is_leap(y) {29} else {28} }
}
fn days_before(y: i64) -> i64 { let p = y - 1; p * 365 + p / 4 - p / 100 + p / 400 }
fn to_idx(y: i64, m: i64, d: i64) -> i64 {
    let mut r = days_before(y);
    for mm in 1..m { r += mlen(y, mm); }
    r + d - 1
}
fn from_idx(idx: i64) -> (i64, i64, i64) {
    let mut y = idx * 400 / 146097 + 1;
    if y < 1 { y = 1; }
    while days_before(y + 1) <= idx { y += 1; }
    while days_before(y) > idx { y -= 1; }
    let mut r = idx - days_before(y);
    let mut m = 1;
    while r >= mlen(y, m) { r -= mlen(y, m); m += 1; }
    (y, m, r + 1)
}
fn max_idx() -> i64 { to_idx(9999, 12, 31) }
fn fmt(idx: i64) -> String { let (y, m, d) = from_idx(idx); format!("{:04}-{:02}-{:02}", y, m, d) }
fn digits(b: &[u8]) -> Option<i64> {
    if b.is_empty() || !b.iter().all(|c| c.is_ascii_digit()) { return None; }
    Some(b.iter().fold(0i64, |a, &c| a * 10 + (c - b'0') as i64))
}
fn parse_date(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' { return None; }
    let y = digits(&b[0..4])?; let m = digits(&b[5..7])?; let d = digits(&b[8..10])?;
    if y < 1 || y > 9999 || m < 1 || m > 12 || d < 1 || d > mlen(y, m) { return None; }
    Some(to_idx(y, m, d))
}
fn parse_month(s: &str) -> Option<(i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 7 || b[4] != b'-' { return None; }
    let y = digits(&b[0..4])?; let m = digits(&b[5..7])?;
    if y < 1 || y > 9999 || m < 1 || m > 12 { return None; }
    Some((y, m))
}
fn iso_weeks(y: i64) -> i64 {
    let w = days_before(y) % 7;
    if w == 3 || (w == 2 && is_leap(y)) { 53 } else { 52 }
}
fn parse_iso(s: &str) -> Option<(i64, i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[5] != b'W' || b[8] != b'-' { return None; }
    let y = digits(&b[0..4])?; let w = digits(&b[6..8])?; let d = digits(&b[9..10])?;
    if y < 1 || y > 9999 || d < 1 || d > 7 || w < 1 || w > iso_weeks(y) { return None; }
    Some((y, w, d))
}
fn parse_num(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let (neg, rest) = if !b.is_empty() && b[0] == b'-' { (true, &b[1..]) } else { (false, b) };
    if rest.len() < 1 || rest.len() > 7 { return None; }
    let v = digits(rest)?;
    Some(if neg { -v } else { v })
}
fn parse_count(s: &str) -> Option<i64> {
    match s { "1"=>Some(1),"2"=>Some(2),"3"=>Some(3),"4"=>Some(4),"5"=>Some(5),
        "-1"=>Some(-1),"-2"=>Some(-2),"-3"=>Some(-3),"-4"=>Some(-4),"-5"=>Some(-5), _=>None }
}
fn parse_wd(s: &str) -> Option<i64> {
    ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].iter().position(|&x| x == s).map(|p| p as i64)
}
fn wcount(n: i64) -> i64 { (n / 7) * 5 + std::cmp::min(n % 7, 5) }

const BQ: &str = "ERROR bad query";
const ID: &str = "ERROR invalid date";
const BN: &str = "ERROR bad number";
const BW: &str = "ERROR bad weekday";
const OR: &str = "ERROR out of range";

fn main() {
    let mut raw = Vec::new();
    io::stdin().read_to_end(&mut raw).unwrap();
    let input = String::from_utf8_lossy(&raw).into_owned();
    let mut out = String::new();
    let mut hol: BTreeSet<i64> = BTreeSet::new();
    let names = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
    let mx = max_idx();
    for line in input.split('\n') {
        let t: Vec<&str> = line.split(|c| c == ' ' || c == '\t').filter(|x| !x.is_empty()).collect();
        if t.is_empty() { continue; }
        let a = &t[1..];
        let res: String = (|| -> String {
            let need = match t[0] {
                "valid"|"weekday"|"isoweek"|"fromiso"|"holiday" => 1,
                "add"|"diff"|"addmonths"|"workdays" => 2,
                "nth" => 3,
                _ => return BQ.to_string(),
            };
            if a.len() != need { return BQ.to_string(); }
            match t[0] {
                "valid" => (if parse_date(a[0]).is_some() {"YES"} else {"NO"}).to_string(),
                "weekday" => match parse_date(a[0]) { None => ID.into(), Some(i) => names[(i % 7) as usize].into() },
                "add" => {
                    let Some(i) = parse_date(a[0]) else { return ID.into() };
                    let Some(n) = parse_num(a[1]) else { return BN.into() };
                    let r = i + n;
                    if r < 0 || r > mx { OR.into() } else { fmt(r) }
                }
                "diff" => {
                    let Some(i) = parse_date(a[0]) else { return ID.into() };
                    let Some(j) = parse_date(a[1]) else { return ID.into() };
                    (j - i).to_string()
                }
                "addmonths" => {
                    let Some(i) = parse_date(a[0]) else { return ID.into() };
                    let Some(n) = parse_num(a[1]) else { return BN.into() };
                    let (y, m, d) = from_idx(i);
                    let tot = y * 12 + (m - 1) + n;
                    let ty = tot.div_euclid(12); let tm = tot.rem_euclid(12) + 1;
                    if ty < 1 || ty > 9999 { return OR.into(); }
                    let td = std::cmp::min(d, mlen(ty, tm));
                    fmt(to_idx(ty, tm, td))
                }
                "isoweek" => {
                    let Some(i) = parse_date(a[0]) else { return ID.into() };
                    let wd = i % 7;
                    let th = i - wd + 3;
                    let (ty, _, _) = from_idx(th);
                    let doy = th - days_before(ty) + 1;
                    format!("{:04}-W{:02}-{}", ty, 1 + (doy - 1) / 7, wd + 1)
                }
                "fromiso" => {
                    let Some((y, w, d)) = parse_iso(a[0]) else { return ID.into() };
                    let j4 = days_before(y) + 3;
                    let mon = j4 - j4.rem_euclid(7);
                    let r = mon + (w - 1) * 7 + (d - 1);
                    if r < 0 || r > mx { OR.into() } else { fmt(r) }
                }
                "nth" => {
                    let Some(k) = parse_count(a[0]) else { return BN.into() };
                    let Some(wd) = parse_wd(a[1]) else { return BW.into() };
                    let Some((y, m)) = parse_month(a[2]) else { return ID.into() };
                    let first = to_idx(y, m, 1);
                    let len = mlen(y, m);
                    if k > 0 {
                        let off = (wd - first % 7).rem_euclid(7) + 7 * (k - 1);
                        if off < len { fmt(first + off) } else { "NONE".into() }
                    } else {
                        let last = first + len - 1;
                        let back = (last % 7 - wd).rem_euclid(7) + 7 * (-k - 1);
                        if back < len { fmt(last - back) } else { "NONE".into() }
                    }
                }
                "workdays" => {
                    let Some(i) = parse_date(a[0]) else { return ID.into() };
                    let Some(j) = parse_date(a[1]) else { return ID.into() };
                    let (lo, hi) = if i <= j { (i, j) } else { (j, i) };
                    let c = wcount(hi + 1) - wcount(lo) - hol.range(lo..=hi).count() as i64;
                    c.to_string()
                }
                "holiday" => {
                    let Some(i) = parse_date(a[0]) else { return ID.into() };
                    if i % 7 < 5 { hol.insert(i); }
                    "OK".into()
                }
                _ => BQ.into(),
            }
        })();
        out.push_str(&res);
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```