```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

fn parse_amount(t: &[u8]) -> Option<i128> {
    let (ip, fp) = match t.iter().position(|&b| b == b'.') {
        Some(p) => (&t[..p], Some(&t[p + 1..])),
        None => (t, None),
    };
    if ip.is_empty() || ip.len() > 15 || !ip.iter().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let mut v: i128 = 0;
    for &b in ip {
        v = v * 10 + (b - b'0') as i128;
    }
    let frac: i128 = match fp {
        None => 0,
        Some(f) => {
            if f.is_empty() || f.len() > 2 || !f.iter().all(|b| b.is_ascii_digit()) {
                return None;
            }
            let mut c: i128 = 0;
            for &b in f {
                c = c * 10 + (b - b'0') as i128;
            }
            if f.len() == 1 {
                c *= 10;
            }
            c
        }
    };
    let cents = v * 100 + frac;
    if cents <= 0 {
        None
    } else {
        Some(cents)
    }
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut out: Vec<u8> = Vec::new();
    let mut accounts: BTreeMap<Vec<u8>, i128> = BTreeMap::new();

    for line in input.split(|&b| b == b'\n') {
        let toks: Vec<&[u8]> = line
            .split(|b| b.is_ascii_whitespace())
            .filter(|t| !t.is_empty())
            .collect();
        if toks.is_empty() {
            continue;
        }
        let cmd = toks[0];
        let res: &str;
        if cmd == &b"OPEN"[..] && toks.len() == 2 {
            let name = toks[1].to_vec();
            if accounts.contains_key(&name) {
                res = "ERR account exists";
            } else {
                accounts.insert(name, 0);
                res = "OK";
            }
        } else if cmd == &b"DEPOSIT"[..] && toks.len() == 3 {
            match parse_amount(toks[2]) {
                None => res = "ERR invalid amount",
                Some(amt) => {
                    let name = toks[1].to_vec();
                    match accounts.get_mut(&name) {
                        None => res = "ERR no such account",
                        Some(b) => {
                            *b += amt;
                            res = "OK";
                        }
                    }
                }
            }
        } else if cmd == &b"WITHDRAW"[..] && toks.len() == 3 {
            match parse_amount(toks[2]) {
                None => res = "ERR invalid amount",
                Some(amt) => {
                    let name = toks[1].to_vec();
                    match accounts.get_mut(&name) {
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
        } else if cmd == &b"TRANSFER"[..] && toks.len() == 4 {
            match parse_amount(toks[3]) {
                None => res = "ERR invalid amount",
                Some(amt) => {
                    let from = toks[1].to_vec();
                    let to = toks[2].to_vec();
                    if !accounts.contains_key(&from) || !accounts.contains_key(&to) {
                        res = "ERR no such account";
                    } else if from == to {
                        res = "ERR same account";
                    } else {
                        let fb = accounts[&from];
                        if fb < amt {
                            res = "ERR insufficient funds";
                        } else {
                            *accounts.get_mut(&from).unwrap() -= amt;
                            *accounts.get_mut(&to).unwrap() += amt;
                            res = "OK";
                        }
                    }
                }
            }
        } else {
            res = "ERR bad command";
        }
        out.extend_from_slice(res.as_bytes());
        out.push(b'\n');
    }

    out.extend_from_slice(b"BALANCES\n");
    for (name, bal) in &accounts {
        out.extend_from_slice(name);
        out.push(b' ');
        let s = format!("{}.{:02}", bal / 100, bal % 100);
        out.extend_from_slice(s.as_bytes());
        out.push(b'\n');
    }

    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(&out).unwrap();
    lock.flush().unwrap();
}
```