use std::fmt::Write as _;
use std::io::{self, Read, Write};

const BASE: u64 = 1_000_000_000;
const BASE_DIGITS: usize = 9;

/// Parses a decimal integer into `(is_negative, limbs)`, limbs little-endian in base `10^9`.
fn parse(s: &str) -> (bool, Vec<u64>) {
    let (neg, digits) = match s.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, s),
    };
    let limbs = digits
        .as_bytes()
        .rchunks(BASE_DIGITS)
        .map(|chunk| chunk.iter().fold(0u64, |acc, &d| acc * 10 + u64::from(d - b'0')))
        .collect();
    (neg, limbs)
}

/// Schoolbook multiplication; 20 000 digits is ~2 200 limbs, so ~5M limb products.
fn multiply(a: &[u64], b: &[u64]) -> Vec<u64> {
    let mut res = vec![0u64; a.len() + b.len()];
    for (i, &x) in a.iter().enumerate() {
        let mut carry = 0u64;
        for (j, &y) in b.iter().enumerate() {
            // res < 10^9, x*y < 10^18, carry < 2*10^9: well within u64.
            let cur = res[i + j] + x * y + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + b.len()] += carry;
    }
    while res.len() > 1 && res.last() == Some(&0) {
        res.pop();
    }
    res
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_ascii_whitespace();
    let (neg_a, a) = parse(it.next().unwrap());
    let (neg_b, b) = parse(it.next().unwrap());

    let prod = multiply(&a, &b);
    let is_zero = prod == [0];

    let mut out = String::with_capacity(prod.len() * BASE_DIGITS + 2);
    if neg_a != neg_b && !is_zero {
        out.push('-');
    }
    let mut limbs = prod.iter().rev();
    write!(out, "{}", limbs.next().unwrap()).unwrap();
    for limb in limbs {
        write!(out, "{limb:09}").unwrap();
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
