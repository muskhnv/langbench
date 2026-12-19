Accounts are kept in a `BTreeMap` keyed by name bytes, so the final listing comes out in byte order. Balances are stored as integer cents in an `i64`, so no floating point is used.

1. **Reading lines.** Input is read as raw bytes. Each line is split on spaces and tabs. A stray `\r` is also treated as a separator, so Windows line endings work. Lines with no tokens are skipped and print nothing.
2. **Parsing amounts.** An amount must match `^[0-9]{1,15}(\.[0-9]{1,2})?$` and be greater than zero. It is converted to cents, padding a one-digit fraction with a zero (`7.5` becomes 750 cents). The largest possible value is under 10^17, which fits easily in `i64`.
3. **Checking commands.** The checks run in the required order:
   1. A wrong command or token count gives `ERR bad command`.
   2. `OPEN` of an existing account gives `ERR account exists`.
   3. A bad amount gives `ERR invalid amount`.
   4. A missing account gives `ERR no such account`; for `TRANSFER`, `<from>` is checked before `<to>`.
   5. A transfer to the same account gives `ERR same account`.
   6. A withdrawal or transfer above the balance gives `ERR insufficient funds`.
4. **Output.** After the last command it prints `BALANCES`, then each account with its cents shown as `units.cc` with two decimals.

```rust
use std::collections::BTreeMap;
use std::io::{self, Read, Write};

fn parse_amount(t: &[u8]) -> Option<i64> {
    let (ip, fp) = match t.iter().position(|&c| c == b'.') {
        Some(p) => (&t[..p], Some(&t[p + 1..])),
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
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    let mut acc: BTreeMap<Vec<u8>, i64> = BTreeMap::new();

    for line in input.split(|&c| c == b'\n') {
        let toks: Vec<&[u8]> = line
            .split(|&c| c == b' ' || c == b'\t' || c == b'\r')
            .filter(|t| !t.is_empty())
            .collect();
        if toks.is_empty() {
            continue;
        }
        let res: &str = (|| {
            match (toks[0], toks.len()) {
                (b"OPEN", 2) => {
                    if acc.contains_key(toks[1]) {
                        return "ERR account exists";
                    }
                    acc.insert(toks[1].to_vec(), 0);
                    "OK"
                }
                (b"DEPOSIT", 3) => {
                    let a = match parse_amount(toks[2]) {
                        Some(a) => a,
                        None => return "ERR invalid amount",
                    };
                    match acc.get_mut(toks[1]) {
                        None => "ERR no such account",
                        Some(b) => {
                            *b += a;
                            "OK"
                        }
                    }
                }
                (b"WITHDRAW", 3) => {
                    let a = match parse_amount(toks[2]) {
                        Some(a) => a,
                        None => return "ERR invalid amount",
                    };
                    match acc.get_mut(toks[1]) {
                        None => "ERR no such account",
                        Some(b) => {
                            if *b < a {
                                return "ERR insufficient funds";
                            }
                            *b -= a;
                            "OK"
                        }
                    }
                }
                (b"TRANSFER", 4) => {
                    let a = match parse_amount(toks[3]) {
                        Some(a) => a,
                        None => return "ERR invalid amount",
                    };
                    if !acc.contains_key(toks[1]) || !acc.contains_key(toks[2]) {
                        return "ERR no such account";
                    }
                    if toks[1] == toks[2] {
                        return "ERR same account";
                    }
                    let fb = acc[toks[1]];
                    if fb < a {
                        return "ERR insufficient funds";
                    }
                    *acc.get_mut(toks[1]).unwrap() -= a;
                    *acc.get_mut(toks[2]).unwrap() += a;
                    "OK"
                }
                _ => "ERR bad command",
            }
        })();
        out.write_all(res.as_bytes()).unwrap();
        out.write_all(b"\n").unwrap();
    }
    out.write_all(b"BALANCES\n").unwrap();
    for (k, v) in &acc {
        out.write_all(k).unwrap();
        writeln!(out, " {}.{:02}", v / 100, v % 100).unwrap();
    }
}
```