use std::io::{self, Read, Write};

// Dates are day numbers: 0001-01-01 is day 0 (a Monday), so n % 7 is the
// weekday with 0 = Monday.

const MAX_DAY: i64 = 3_652_058; // 9999-12-31

const WD_SHORT: [&str; 7] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const WD_LONG: [&str; 7] = [
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
];
const COUNTS: [&str; 10] = ["1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"];

enum QueryError {
    BadQuery,
    InvalidDate,
    BadNumber,
    BadWeekday,
    OutOfRange,
}

impl QueryError {
    fn message(&self) -> &'static str {
        match self {
            QueryError::BadQuery => "ERROR bad query",
            QueryError::InvalidDate => "ERROR invalid date",
            QueryError::BadNumber => "ERROR bad number",
            QueryError::BadWeekday => "ERROR bad weekday",
            QueryError::OutOfRange => "ERROR out of range",
        }
    }
}

type Answer = Result<String, QueryError>;

fn is_leap(y: i64) -> bool {
    y % 4 == 0 && (y % 100 != 0 || y % 400 == 0)
}

fn month_len(y: i64, m: i64) -> i64 {
    const LEN: [i64; 12] = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if m == 2 && is_leap(y) { 29 } else { LEN[(m - 1) as usize] }
}

/// Day number of January 1 of year `y`.
fn year_start(y: i64) -> i64 {
    let p = y - 1;
    p * 365 + p / 4 - p / 100 + p / 400
}

fn to_days(y: i64, m: i64, d: i64) -> i64 {
    year_start(y) + (1..m).map(|i| month_len(y, i)).sum::<i64>() + d - 1
}

fn from_days(n: i64) -> (i64, i64, i64) {
    let mut y = n * 400 / 146_097 + 1; // within one of the true year
    while year_start(y) > n {
        y -= 1;
    }
    while year_start(y + 1) <= n {
        y += 1;
    }
    let mut r = n - year_start(y);
    let mut m = 1;
    while r >= month_len(y, m) {
        r -= month_len(y, m);
        m += 1;
    }
    (y, m, r + 1)
}

fn format_date(n: i64) -> Answer {
    if !(0..=MAX_DAY).contains(&n) {
        return Err(QueryError::OutOfRange);
    }
    let (y, m, d) = from_days(n);
    Ok(format!("{y:04}-{m:02}-{d:02}"))
}

/// Checks `tok` against a pattern where `9` stands for any digit and every
/// other character must match literally.
fn matches(tok: &str, pattern: &str) -> bool {
    tok.len() == pattern.len()
        && tok.bytes().zip(pattern.bytes()).all(|(c, p)| match p {
            b'9' => c.is_ascii_digit(),
            _ => c == p,
        })
}

/// Value of a string already known to consist of ASCII digits.
fn digits(s: &str) -> i64 {
    s.bytes().fold(0, |v, c| v * 10 + i64::from(c - b'0'))
}

fn parse_date(tok: &str) -> Option<i64> {
    if !matches(tok, "9999-99-99") {
        return None;
    }
    let (y, m, d) = (digits(&tok[0..4]), digits(&tok[5..7]), digits(&tok[8..10]));
    if y < 1 || !(1..=12).contains(&m) || d < 1 || d > month_len(y, m) {
        return None;
    }
    Some(to_days(y, m, d))
}

fn date_arg(tok: &str) -> Result<i64, QueryError> {
    parse_date(tok).ok_or(QueryError::InvalidDate)
}

fn number_arg(tok: &str) -> Result<i64, QueryError> {
    let (negative, body) = match tok.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, tok),
    };
    if body.is_empty() || body.len() > 7 || !body.bytes().all(|c| c.is_ascii_digit()) {
        return Err(QueryError::BadNumber);
    }
    let v = digits(body);
    Ok(if negative { -v } else { v })
}

fn iso_weeks(y: i64) -> i64 {
    let jan1 = year_start(y) % 7;
    if jan1 == 3 || (jan1 == 2 && is_leap(y)) { 53 } else { 52 }
}

fn add_months(n: i64, k: i64) -> Answer {
    let (y, m, d) = from_days(n);
    let idx = y * 12 + (m - 1) + k; // months since 0000-01
    if !(12..10_000 * 12).contains(&idx) {
        return Err(QueryError::OutOfRange);
    }
    let (ny, nm) = (idx / 12, idx % 12 + 1);
    format_date(to_days(ny, nm, d.min(month_len(ny, nm))))
}

fn iso_week(n: i64) -> String {
    let wd = n % 7;
    let thu = n - wd + 3;
    let (ty, _, _) = from_days(thu);
    let week = (thu - year_start(ty)) / 7 + 1;
    format!("{ty:04}-W{week:02}-{}", wd + 1)
}

fn from_iso(tok: &str) -> Answer {
    if !matches(tok, "9999-W99-9") {
        return Err(QueryError::InvalidDate);
    }
    let (y, w, d) = (digits(&tok[0..4]), digits(&tok[6..8]), digits(&tok[9..10]));
    if y < 1 || !(1..=7).contains(&d) || w < 1 || w > iso_weeks(y) {
        return Err(QueryError::InvalidDate);
    }
    let jan4 = year_start(y) + 3;
    let week1 = jan4 - jan4 % 7; // Monday of the week containing January 4
    format_date(week1 + (w - 1) * 7 + d - 1)
}

fn nth(ktok: &str, wtok: &str, mtok: &str) -> Answer {
    if !COUNTS.contains(&ktok) {
        return Err(QueryError::BadNumber);
    }
    let k: i64 = ktok.parse().unwrap();
    let wd = WD_SHORT
        .iter()
        .position(|&s| s == wtok)
        .ok_or(QueryError::BadWeekday)? as i64;
    if !matches(mtok, "9999-99") {
        return Err(QueryError::InvalidDate);
    }
    let (y, m) = (digits(&mtok[0..4]), digits(&mtok[5..7]));
    if y < 1 || !(1..=12).contains(&m) {
        return Err(QueryError::InvalidDate);
    }
    let first = to_days(y, m, 1);
    let last = first + month_len(y, m) - 1;
    let n = if k > 0 {
        first + (wd - first % 7).rem_euclid(7) + (k - 1) * 7
    } else {
        last - (last % 7 - wd).rem_euclid(7) + (k + 1) * 7
    };
    if (first..=last).contains(&n) { format_date(n) } else { Ok("NONE".to_string()) }
}

/// Number of Monday-to-Friday days among day numbers 0 .. n-1.
fn weekdays_before(n: i64) -> i64 {
    n / 7 * 5 + (n % 7).min(5)
}

#[derive(Default)]
struct Calendar {
    holidays: Vec<i64>, // sorted, distinct, Monday-to-Friday only
}

impl Calendar {
    fn add_holiday(&mut self, n: i64) {
        if n % 7 < 5 {
            if let Err(i) = self.holidays.binary_search(&n) {
                self.holidays.insert(i, n);
            }
        }
    }

    fn workdays(&self, a: i64, b: i64) -> i64 {
        let (lo, hi) = (a.min(b), a.max(b));
        let marked = self.holidays.partition_point(|&h| h <= hi)
            - self.holidays.partition_point(|&h| h < lo);
        weekdays_before(hi + 1) - weekdays_before(lo) - marked as i64
    }

    fn run(&mut self, cmd: &str, args: &[&str]) -> Answer {
        let arity = match cmd {
            "valid" | "weekday" | "isoweek" | "fromiso" | "holiday" => 1,
            "add" | "diff" | "addmonths" | "workdays" => 2,
            "nth" => 3,
            _ => return Err(QueryError::BadQuery),
        };
        if args.len() != arity {
            return Err(QueryError::BadQuery);
        }
        match cmd {
            "valid" => {
                let answer = if parse_date(args[0]).is_some() { "YES" } else { "NO" };
                return Ok(answer.to_string());
            }
            "fromiso" => return from_iso(args[0]),
            "nth" => return nth(args[0], args[1], args[2]),
            _ => {}
        }

        // Every remaining command starts with a date.
        let a = date_arg(args[0])?;
        match cmd {
            "weekday" => Ok(WD_LONG[(a % 7) as usize].to_string()),
            "isoweek" => Ok(iso_week(a)),
            "holiday" => {
                self.add_holiday(a);
                Ok("OK".to_string())
            }
            "add" => format_date(a + number_arg(args[1])?),
            "addmonths" => add_months(a, number_arg(args[1])?),
            "diff" => Ok((date_arg(args[1])? - a).to_string()),
            _ => Ok(self.workdays(a, date_arg(args[1])?).to_string()),
        }
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();

    let mut calendar = Calendar::default();
    let mut out = String::new();
    let mut toks: Vec<&str> = Vec::with_capacity(8);
    for line in input.split('\n') {
        toks.clear();
        toks.extend(line.split([' ', '\t']).filter(|t| !t.is_empty()));
        let Some((&cmd, args)) = toks.split_first() else {
            continue;
        };
        match calendar.run(cmd, args) {
            Ok(answer) => out.push_str(&answer),
            Err(e) => out.push_str(e.message()),
        }
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
