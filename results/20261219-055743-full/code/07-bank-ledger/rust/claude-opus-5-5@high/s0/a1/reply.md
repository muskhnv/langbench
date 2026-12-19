Each line is split into tokens and run through the six checks in the order the statement gives. Balances are stored as integer cents in a `BTreeMap`, so the final listing comes out in byte order.

- **Amounts:** an amount must have 1–15 integer digits and, optionally, a `.` followed by 1–2 digits. It is converted straight to cents (a single fractional digit is multiplied by 10), and it must be greater than zero. No floating point is used. Balances stay below 10^15, so cents stay below 10^17 and fit in an `i64`.
- **Tokens and blank lines:** tokens are separated by spaces or tabs. A trailing `\r` is stripped, so Windows line endings work. A line with no tokens is skipped and prints nothing.
- **Check order:** the token count is checked per command first. The "account exists" check applies only to `OPEN`. Then come the amount, the account lookup (`<from>` before `<to>`), the same-account check and finally the balance check.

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
    v *= 100;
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
        v += fv;
    }
    if v > 0 { Some(v) } else { None }
}

fn main() {
    let mut raw = Vec::new();
    io::stdin().read_to_end(&mut raw).unwrap();
    let text = String::from_utf8_lossy(&raw);
    let mut acc: BTreeMap<String, i64> = BTreeMap::new();
    let mut out = String::new();
    for line in text.split('\n') {
        let line = line.strip_suffix('\r').unwrap_or(line);
        let t: Vec<&str> = line
            .split(|c| c == ' ' || c == '\t' || c == '\r')
            .filter(|x| !x.is_empty())
            .collect();
        if t.is_empty() {
            continue;
        }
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
                    } else {
                        let fb = *acc.get(t[1]).unwrap();
                        if fb < a {
                            "ERR insufficient funds"
                        } else {
                            *acc.get_mut(t[1]).unwrap() -= a;
                            *acc.get_mut(t[2]).unwrap() += a;
                            "OK"
                        }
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