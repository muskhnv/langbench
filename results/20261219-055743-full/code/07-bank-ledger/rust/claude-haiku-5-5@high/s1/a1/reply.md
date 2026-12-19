```rust
use std::collections::BTreeMap;
use std::fmt::Write as FmtWrite;
use std::io::{self, Read, Write};

fn parse_amt(s: &str) -> Option<i128> {
    let (ip, fp) = match s.find('.') {
        Some(i) => (&s[..i], Some(&s[i + 1..])),
        None => (s, None),
    };
    if ip.is_empty() || ip.len() > 15 || !ip.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let v: i128 = ip.parse().ok()?;
    let cents: i128 = match fp {
        None => 0,
        Some(f) => {
            if f.is_empty() || f.len() > 2 || !f.bytes().all(|c| c.is_ascii_digit()) {
                return None;
            }
            let x: i128 = f.parse().ok()?;
            if f.len() == 1 { x * 10 } else { x }
        }
    };
    let total = v * 100 + cents;
    if total <= 0 { None } else { Some(total) }
}

fn fmt_money(c: i128) -> String {
    format!("{}.{:02}", c / 100, c % 100)
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();

    let mut out = String::new();
    let mut accts: BTreeMap<String, i128> = BTreeMap::new();

    for line in input.lines() {
        let toks: Vec<&str> = line.split_ascii_whitespace().collect();
        if toks.is_empty() {
            continue;
        }
        match toks[0] {
            "OPEN" if toks.len() == 2 => {
                if accts.contains_key(toks[1]) {
                    out.push_str("ERR account exists\n");
                } else {
                    accts.insert(toks[1].to_string(), 0);
                    out.push_str("OK\n");
                }
            }
            "DEPOSIT" if toks.len() == 3 => {
                match parse_amt(toks[2]) {
                    None => out.push_str("ERR invalid amount\n"),
                    Some(a) => {
                        if let Some(bal) = accts.get_mut(toks[1]) {
                            *bal += a;
                            out.push_str("OK\n");
                        } else {
                            out.push_str("ERR no such account\n");
                        }
                    }
                }
            }
            "WITHDRAW" if toks.len() == 3 => {
                match parse_amt(toks[2]) {
                    None => out.push_str("ERR invalid amount\n"),
                    Some(a) => {
                        match accts.get_mut(toks[1]) {
                            None => out.push_str("ERR no such account\n"),
                            Some(bal) => {
                                if *bal < a {
                                    out.push_str("ERR insufficient funds\n");
                                } else {
                                    *bal -= a;
                                    out.push_str("OK\n");
                                }
                            }
                        }
                    }
                }
            }
            "TRANSFER" if toks.len() == 4 => {
                let from = toks[1];
                let to = toks[2];
                match parse_amt(toks[3]) {
                    None => out.push_str("ERR invalid amount\n"),
                    Some(a) => {
                        if !accts.contains_key(from) || !accts.contains_key(to) {
                            out.push_str("ERR no such account\n");
                        } else if from == to {
                            out.push_str("ERR same account\n");
                        } else {
                            let fb = *accts.get(from).unwrap();
                            if fb < a {
                                out.push_str("ERR insufficient funds\n");
                            } else {
                                *accts.get_mut(from).unwrap() -= a;
                                *accts.get_mut(to).unwrap() += a;
                                out.push_str("OK\n");
                            }
                        }
                    }
                }
            }
            _ => {
                out.push_str("ERR bad command\n");
            }
        }
    }

    out.push_str("BALANCES\n");
    for (name, bal) in &accts {
        writeln!(out, "{} {}", name, fmt_money(*bal)).unwrap();
    }

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
    handle.flush().unwrap();
}
```