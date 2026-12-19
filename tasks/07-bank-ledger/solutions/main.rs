use std::collections::HashMap;
use std::fmt::Write as _;
use std::io::{self, Read, Write};

/// Parses `^[0-9]{1,15}(\.[0-9]{1,2})?$` into cents; `None` if invalid or zero.
fn parse_cents(tok: &str) -> Option<i64> {
    let (whole, frac) = match tok.split_once('.') {
        Some((w, f)) => (w, Some(f)),
        None => (tok, None),
    };
    let all_digits = |s: &str| s.bytes().all(|b| b.is_ascii_digit());
    if !(1..=15).contains(&whole.len()) || !all_digits(whole) {
        return None;
    }
    let mut cents: i64 = whole.parse::<i64>().ok()? * 100;
    if let Some(f) = frac {
        if !(1..=2).contains(&f.len()) || !all_digits(f) {
            return None;
        }
        let v: i64 = f.parse().ok()?;
        cents += if f.len() == 1 { v * 10 } else { v };
    }
    (cents > 0).then_some(cents)
}

fn run<'a>(parts: &[&'a str], accounts: &mut HashMap<&'a str, i64>) -> &'static str {
    let arity = match parts[0] {
        "OPEN" => 2,
        "DEPOSIT" | "WITHDRAW" => 3,
        "TRANSFER" => 4,
        _ => return "ERR bad command",
    };
    if parts.len() != arity {
        return "ERR bad command";
    }
    if parts[0] == "OPEN" {
        if accounts.contains_key(parts[1]) {
            return "ERR account exists";
        }
        accounts.insert(parts[1], 0);
        return "OK";
    }
    let Some(amount) = parse_cents(parts[arity - 1]) else {
        return "ERR invalid amount";
    };
    let names = &parts[1..arity - 1];
    if names.iter().any(|n| !accounts.contains_key(n)) {
        return "ERR no such account";
    }
    let from = names[0];
    match parts[0] {
        "DEPOSIT" => {
            *accounts.get_mut(from).unwrap() += amount;
            return "OK";
        }
        "TRANSFER" if names[1] == from => return "ERR same account",
        _ => {}
    }
    let balance = accounts.get_mut(from).unwrap();
    if *balance < amount {
        return "ERR insufficient funds";
    }
    *balance -= amount;
    if let Some(&to) = names.get(1) {
        *accounts.get_mut(to).unwrap() += amount;
    }
    "OK"
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();

    let mut accounts: HashMap<&str, i64> = HashMap::new();
    let mut out = String::new();
    let mut parts: Vec<&str> = Vec::with_capacity(8);
    for line in input.split('\n') {
        parts.clear();
        parts.extend(line.split([' ', '\t']).filter(|t| !t.is_empty()));
        if !parts.is_empty() {
            out.push_str(run(&parts, &mut accounts));
            out.push('\n');
        }
    }

    out.push_str("BALANCES\n");
    let mut sorted: Vec<(&str, i64)> = accounts.into_iter().collect();
    sorted.sort_unstable();
    for (name, cents) in sorted {
        writeln!(out, "{name} {}.{:02}", cents / 100, cents % 100).unwrap();
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
