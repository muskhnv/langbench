The program reads all of stdin, handles each line in turn, and writes all output at the end.

- **Money:** every amount is stored as an exact integer number of cents (`i64`). A balance below 10^15 is at most about 10^17 cents, which fits safely in `i64`, so no floating point is needed.
- **Parsing amounts:** the amount is checked by hand against `^[0-9]{1,15}(\.[0-9]{1,2})?$` and must be greater than zero. A single fractional digit is scaled, so `.5` after the integer part means 50 cents.
- **Lines and tokens:** a trailing `\r` is stripped from each line. A line with only whitespace is skipped. Tokens are split on spaces and tabs.
- **Checks:** the six checks run in exactly the order the spec gives. For `TRANSFER`, `<from>` is checked before `<to>`.
- **Output:** accounts are kept in a `BTreeMap`, so the final `BALANCES` listing comes out in byte order of names.

```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

fn parse_amount(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let (ip, fp) = match s.find('.') {
        Some(p) => (&b[..p], Some(&b[p + 1..])),
        None => (b, None),
    };
    if ip.is_empty() || ip.len() > 15 || !ip.iter().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let mut v: i64 = 0;
    for &c in ip {
        v = v * 10 + (c - b'0') as i64;
    }
    let mut cents = v * 100;
    if let Some(f) = fp {
        if f.is_empty() || f.len() > 2 || !f.iter().all(|c| c.is_ascii_digit()) {
            return None;
        }
        let mut fv = 0i64;
        for &c in f {
            fv = fv * 10 + (c - b'0') as i64;
        }
        if f.len() == 1 {
            fv *= 10;
        }
        cents += fv;
    }
    if cents > 0 { Some(cents) } else { None }
}

fn main() {
    let mut raw = Vec::new();
    io::stdin().read_to_end(&mut raw).unwrap();
    let input = String::from_utf8_lossy(&raw);
    let mut out = String::new();
    let mut acc: BTreeMap<String, i64> = BTreeMap::new();
    for line in input.split('\n') {
        let line = line.strip_suffix('\r').unwrap_or(line);
        if line.chars().all(|c| c.is_ascii_whitespace()) {
            continue;
        }
        let t: Vec<&str> = line
            .split(|c| c == ' ' || c == '\t')
            .filter(|x| !x.is_empty())
            .collect();
        let res: &str = match (t[0], t.len()) {
            ("OPEN", 2) => {
                if acc.contains_key(t[1]) {
                    "ERR account exists"
                } else {
                    acc.insert(t[1].to_string(), 0);
                    "OK"
                }
            }
            ("DEPOSIT", 3) => match parse_amount(t[2]) {
                None => "ERR invalid amount",
                Some(a) => match acc.get_mut(t[1]) {
                    None => "ERR no such account",
                    Some(b) => {
                        *b += a;
                        "OK"
                    }
                },
            },
            ("WITHDRAW", 3) => match parse_amount(t[2]) {
                None => "ERR invalid amount",
                Some(a) => match acc.get_mut(t[1]) {
                    None => "ERR no such account",
                    Some(b) => {
                        if *b < a {
                            "ERR insufficient funds"
                        } else {
                            *b -= a;
                            "OK"
                        }
                    }
                },
            },
            ("TRANSFER", 4) => match parse_amount(t[3]) {
                None => "ERR invalid amount",
                Some(a) => {
                    if !acc.contains_key(t[1]) || !acc.contains_key(t[2]) {
                        "ERR no such account"
                    } else if t[1] == t[2] {
                        "ERR same account"
                    } else if acc[t[1]] < a {
                        "ERR insufficient funds"
                    } else {
                        *acc.get_mut(t[1]).unwrap() -= a;
                        *acc.get_mut(t[2]).unwrap() += a;
                        "OK"
                    }
                }
            },
            _ => "ERR bad command",
        };
        out.push_str(res);
        out.push('\n');
    }
    out.push_str("BALANCES\n");
    for (k, v) in &acc {
        out.push_str(&format!("{} {}.{:02}\n", k, v / 100, v % 100));
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```