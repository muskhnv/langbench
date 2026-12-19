Every date is converted to a single day number, counted from 0001-01-01 as day 0. That day is a Monday, so the weekday is simply `n mod 7`. All the queries become arithmetic on these numbers, and none of them step through the calendar day by day.

**Day numbers.** Two standard closed-form algorithms (Howard Hinnant's) convert between `(year, month, day)` and a day count. Subtracting the count for 0001-01-01 gives the day number. The supported range is from day 0 up to the day number of 9999-12-31.

**`add` and `diff`.** `add` checks that `n + N` stays inside that range and prints `ERROR out of range` otherwise. `diff` returns `n2 - n1`.

**`addmonths`.**
1. Compute the total month index `y*12 + (m-1) + N`.
2. Split it back into year and month with Euclidean division.
3. Reject a target year outside 1–9999 as out of range.
4. Clamp the day to the length of the target month.

**`isoweek`.**
1. Find the Thursday of the date's week: `T = n - wd + 3`.
2. Convert `T` back to a calendar date; its year is the ISO year.
3. The week number is `1 + (dayOfYear(T) - 1) / 7`, and the ISO weekday is `wd + 1`.

**`fromiso`.**
1. The year has 53 weeks if January 1 is a Thursday, or if it is a leap year and January 1 is a Wednesday; otherwise 52. A week number above that is an invalid date.
2. The Monday of week 1 is the Monday of the week containing January 4.
3. The result is that Monday plus `(w-1)*7 + (d-1)` days, checked against the supported range.

**`nth`.**
- **Positive K:** take the offset from the first day of the month to the first matching weekday, then add `(K-1)*7`. If that passes the last day of the month, print `NONE`.
- **Negative K:** work back from the last day of the month the same way. Going before day 1 prints `NONE`.

**`workdays`.** The number of Monday–Friday days in `[0, n)` is `(n/7)*5 + min(n%7, 5)`, because day 0 is a Monday. The count for `[a, b]` is therefore `f(b+1) - f(a)`. Holidays that fall on a weekday are stored in a set without duplicates; those inside the range are subtracted. At most 3000 holidays exist, so scanning them is cheap.

**Validation order.**
1. Check the command name and argument count first, giving `ERROR bad query`.
2. Parse the arguments left to right, reporting the first one that fails: date, number/count or weekday name.
3. Check `ERROR out of range` last, on the computed result.

Tokens are split only on spaces and tabs.

```rust
use std::io::{self, Read, Write};
use std::collections::BTreeSet;

fn dfc(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = (if y >= 0 { y } else { y - 399 }) / 400;
    let yoe = y - era * 400;
    let doy = (153 * (m + if m > 2 { -3 } else { 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}
fn cfd(z: i64) -> (i64, i64, i64) {
    let z = z + 719468;
    let era = (if z >= 0 { z } else { z - 146096 }) / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (if m <= 2 { y + 1 } else { y }, m, d)
}
fn base() -> i64 { dfc(1, 1, 1) }
fn num(y: i64, m: i64, d: i64) -> i64 { dfc(y, m, d) - base() }
fn from_num(n: i64) -> (i64, i64, i64) { cfd(n + base()) }
fn maxn() -> i64 { num(9999, 12, 31) }
fn leap(y: i64) -> bool { (y % 4 == 0 && y % 100 != 0) || y % 400 == 0 }
fn mlen(y: i64, m: i64) -> i64 {
    match m { 1 | 3 | 5 | 7 | 8 | 10 | 12 => 31, 4 | 6 | 9 | 11 => 30, _ => if leap(y) { 29 } else { 28 } }
}
fn digits(b: &[u8]) -> Option<i64> {
    if b.is_empty() || !b.iter().all(|c| c.is_ascii_digit()) { return None; }
    Some(b.iter().fold(0i64, |a, &c| a * 10 + (c - b'0') as i64))
}
fn parse_date(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' { return None; }
    let y = digits(&b[0..4])?; let m = digits(&b[5..7])?; let d = digits(&b[8..10])?;
    if y < 1 || y > 9999 || m < 1 || m > 12 || d < 1 || d > mlen(y, m) { return None; }
    Some(num(y, m, d))
}
fn parse_month(s: &str) -> Option<(i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 7 || b[4] != b'-' { return None; }
    let y = digits(&b[0..4])?; let m = digits(&b[5..7])?;
    if y < 1 || y > 9999 || m < 1 || m > 12 { return None; }
    Some((y, m))
}
fn weeks(y: i64) -> i64 {
    let w = num(y, 1, 1).rem_euclid(7); // 0=Mon
    if w == 3 || (leap(y) && w == 2) { 53 } else { 52 }
}
fn parse_iso(s: &str) -> Option<(i64, i64, i64)> {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[5] != b'W' || b[8] != b'-' { return None; }
    let y = digits(&b[0..4])?; let w = digits(&b[6..8])?; let d = digits(&b[9..10])?;
    if y < 1 || y > 9999 || d < 1 || d > 7 || w < 1 || w > weeks(y) { return None; }
    Some((y, w, d))
}
fn parse_n(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let (neg, r) = if !b.is_empty() && b[0] == b'-' { (true, &b[1..]) } else { (false, b) };
    if r.is_empty() || r.len() > 7 { return None; }
    let v = digits(r)?;
    Some(if neg { -v } else { v })
}
fn parse_k(s: &str) -> Option<i64> {
    match s { "1" => Some(1), "2" => Some(2), "3" => Some(3), "4" => Some(4), "5" => Some(5),
        "-1" => Some(-1), "-2" => Some(-2), "-3" => Some(-3), "-4" => Some(-4), "-5" => Some(-5), _ => None }
}
fn parse_wd(s: &str) -> Option<i64> {
    ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].iter().position(|&x| x == s).map(|p| p as i64)
}
fn fmt(n: i64) -> String { let (y, m, d) = from_num(n); format!("{:04}-{:02}-{:02}", y, m, d) }
fn wcount(n: i64) -> i64 { (n / 7) * 5 + std::cmp::min(n % 7, 5) }

const BQ: &str = "ERROR bad query";
const ID: &str = "ERROR invalid date";
const BN: &str = "ERROR bad number";
const BW: &str = "ERROR bad weekday";
const OR: &str = "ERROR out of range";

fn main() {
    let mut inp = String::new();
    io::stdin().read_to_string(&mut inp).unwrap();
    let mut out = String::new();
    let mut hol: BTreeSet<i64> = BTreeSet::new();
    let mx = maxn();
    for line in inp.split('\n') {
        let t: Vec<&str> = line.split(|c| c == ' ' || c == '\t').filter(|x| !x.is_empty()).collect();
        if t.is_empty() { continue; }
        let a = &t[1..];
        let need = match t[0] {
            "valid" | "weekday" | "isoweek" | "fromiso" | "holiday" => 1,
            "add" | "diff" | "addmonths" | "workdays" => 2,
            "nth" => 3,
            _ => usize::MAX,
        };
        let res: String = (|| -> String {
            if need != a.len() { return BQ.into(); }
            match t[0] {
                "valid" => if parse_date(a[0]).is_some() { "YES".into() } else { "NO".into() },
                "weekday" => {
                    let Some(n) = parse_date(a[0]) else { return ID.into() };
                    ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][n.rem_euclid(7) as usize].into()
                }
                "add" => {
                    let Some(n) = parse_date(a[0]) else { return ID.into() };
                    let Some(k) = parse_n(a[1]) else { return BN.into() };
                    let r = n + k;
                    if r < 0 || r > mx { OR.into() } else { fmt(r) }
                }
                "diff" => {
                    let Some(x) = parse_date(a[0]) else { return ID.into() };
                    let Some(y) = parse_date(a[1]) else { return ID.into() };
                    format!("{}", y - x)
                }
                "addmonths" => {
                    let Some(n) = parse_date(a[0]) else { return ID.into() };
                    let Some(k) = parse_n(a[1]) else { return BN.into() };
                    let (y, m, d) = from_num(n);
                    let tot = y * 12 + (m - 1) + k;
                    let ty = tot.div_euclid(12);
                    let tm = tot.rem_euclid(12) + 1;
                    if ty < 1 || ty > 9999 { return OR.into(); }
                    let td = std::cmp::min(d, mlen(ty, tm));
                    fmt(num(ty, tm, td))
                }
                "isoweek" => {
                    let Some(n) = parse_date(a[0]) else { return ID.into() };
                    let wd = n.rem_euclid(7);
                    let th = n - wd + 3;
                    let (ty, _, _) = from_num(th);
                    let doy = th - num(ty, 1, 1) + 1;
                    format!("{:04}-W{:02}-{}", ty, 1 + (doy - 1) / 7, wd + 1)
                }
                "fromiso" => {
                    let Some((y, w, d)) = parse_iso(a[0]) else { return ID.into() };
                    let j4 = num(y, 1, 4);
                    let mon = j4 - j4.rem_euclid(7);
                    let r = mon + (w - 1) * 7 + (d - 1);
                    if r < 0 || r > mx { OR.into() } else { fmt(r) }
                }
                "nth" => {
                    let Some(k) = parse_k(a[0]) else { return BN.into() };
                    let Some(wd) = parse_wd(a[1]) else { return BW.into() };
                    let Some((y, m)) = parse_month(a[2]) else { return ID.into() };
                    let l = mlen(y, m);
                    let f = num(y, m, 1);
                    if k > 0 {
                        let off = (wd - f.rem_euclid(7)).rem_euclid(7);
                        let day = 1 + off + (k - 1) * 7;
                        if day > l { "NONE".into() } else { fmt(num(y, m, day)) }
                    } else {
                        let last = f + l - 1;
                        let off = (last.rem_euclid(7) - wd).rem_euclid(7);
                        let day = l - off - (-k - 1) * 7;
                        if day < 1 { "NONE".into() } else { fmt(num(y, m, day)) }
                    }
                }
                "workdays" => {
                    let Some(x) = parse_date(a[0]) else { return ID.into() };
                    let Some(y) = parse_date(a[1]) else { return ID.into() };
                    let (lo, hi) = if x <= y { (x, y) } else { (y, x) };
                    let c = wcount(hi + 1) - wcount(lo);
                    let h = hol.range(lo..=hi).count() as i64;
                    format!("{}", c - h)
                }
                "holiday" => {
                    let Some(n) = parse_date(a[0]) else { return ID.into() };
                    if n.rem_euclid(7) < 5 { hol.insert(n); }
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