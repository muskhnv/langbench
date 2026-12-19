```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

fn parse_amount(t: &[u8]) -> Option<i64> {
    let (ip, fp) = match t.iter().position(|&c| c == b'.') {
        Some(i) => (&t[..i], Some(&t[i + 1..])),
        None => (t, None),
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
        if f.len() == 1 {
            v += (f[0] - b'0') as i64 * 10;
        } else {
            v += (f[0] - b'0') as i64 * 10 + (f[1] - b'0') as i64;
        }
    }
    if v <= 0 { None } else { Some(v) }
}

fn fmt_balance(c: i64) -> String {
    format!("{}.{:02}", c / 100, c % 100)
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut accounts: BTreeMap<Vec<u8>, i64> = BTreeMap::new();
    let mut out: Vec<u8> = Vec::new();

    for line in input.split(|&c| c == b'\n') {
        let tokens: Vec<&[u8]> = line
            .split(|&c| c == b' ' || c == b'\t' || c == b'\r')
            .filter(|t| !t.is_empty())
            .collect();
        if tokens.is_empty() {
            continue;
        }
        let res: &str;
        match tokens[0] {
            b"OPEN" if tokens.len() == 2 => {
                let name = tokens[1].to_vec();
                if accounts.contains_key(&name) {
                    res = "ERR account exists";
                } else {
                    accounts.insert(name, 0);
                    res = "OK";
                }
            }
            b"DEPOSIT" if tokens.len() == 3 => {
                match parse_amount(tokens[2]) {
                    None => res = "ERR invalid amount",
                    Some(amt) => {
                        let name = tokens[1];
                        match accounts.get_mut(name) {
                            None => res = "ERR no such account",
                            Some(b) => {
                                *b += amt;
                                res = "OK";
                            }
                        }
                    }
                }
            }
            b"WITHDRAW" if tokens.len() == 3 => {
                match parse_amount(tokens[2]) {
                    None => res = "ERR invalid amount",
                    Some(amt) => {
                        let name = tokens[1];
                        match accounts.get_mut(name) {
                            None => res = "ERR no such account",
                            Some(b) => {
                                if *b < amt {
                                    res = "ERR insufficient funds";
                                } else {
                                    *b -= amt;
                                    res = "OK";
                                }
                            }
                        }
                    }
                }
            }
            b"TRANSFER" if tokens.len() == 4 => {
                match parse_amount(tokens[3]) {
                    None => res = "ERR invalid amount",
                    Some(amt) => {
                        let from = tokens[1];
                        let to = tokens[2];
                        if !accounts.contains_key(from) || !accounts.contains_key(to) {
                            res = "ERR no such account";
                        } else if from == to {
                            res = "ERR same account";
                        } else {
                            let fb = *accounts.get(from).unwrap();
                            if fb < amt {
                                res = "ERR insufficient funds";
                            } else {
                                *accounts.get_mut(from).unwrap() -= amt;
                                *accounts.get_mut(to).unwrap() += amt;
                                res = "OK";
                            }
                        }
                    }
                }
            }
            _ => {
                res = "ERR bad command";
            }
        }
        out.extend_from_slice(res.as_bytes());
        out.push(b'\n');
    }

    out.extend_from_slice(b"BALANCES\n");
    for (name, bal) in accounts.iter() {
        out.extend_from_slice(name);
        out.push(b' ');
        out.extend_from_slice(fmt_balance(*bal).as_bytes());
        out.push(b'\n');
    }

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(&out).unwrap();
    lock.flush().unwrap();
}
```