```rust
use std::io::{self, Read, Write};

const BASE: u64 = 1_000_000_000;

fn parse(s: &str) -> (bool, Vec<u64>) {
    let neg = s.starts_with('-');
    let digits = if neg { &s[1..] } else { s };
    let bytes = digits.as_bytes();
    let mut limbs = Vec::new();
    let mut end = bytes.len();
    while end > 0 {
        let start = end.saturating_sub(9);
        let mut v: u64 = 0;
        for &c in &bytes[start..end] {
            v = v * 10 + (c - b'0') as u64;
        }
        limbs.push(v);
        end = start;
    }
    while limbs.len() > 1 && *limbs.last().unwrap() == 0 {
        limbs.pop();
    }
    if limbs.is_empty() {
        limbs.push(0);
    }
    (neg, limbs)
}

fn multiply(a: &[u64], b: &[u64]) -> Vec<u64> {
    let n = a.len();
    let m = b.len();
    let mut res = vec![0u64; n + m];
    for i in 0..n {
        let mut carry: u64 = 0;
        let ai = a[i];
        for j in 0..m {
            let cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        let mut k = i + m;
        while carry > 0 {
            let cur = res[k] + carry;
            res[k] = cur % BASE;
            carry = cur / BASE;
            k += 1;
        }
    }
    while res.len() > 1 && *res.last().unwrap() == 0 {
        res.pop();
    }
    res
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_whitespace();
    let s1 = it.next().unwrap_or("0");
    let s2 = it.next().unwrap_or("0");

    let (n1, a) = parse(s1);
    let (n2, b) = parse(s2);

    let prod = multiply(&a, &b);
    let is_zero = prod.len() == 1 && prod[0] == 0;
    let neg = (n1 ^ n2) && !is_zero;

    let mut out = String::new();
    if neg {
        out.push('-');
    }
    if is_zero {
        out.push('0');
    } else {
        let top = prod.len() - 1;
        out.push_str(&prod[top].to_string());
        for i in (0..top).rev() {
            out.push_str(&format!("{:09}", prod[i]));
        }
    }
    out.push('\n');

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
}
```