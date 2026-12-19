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
