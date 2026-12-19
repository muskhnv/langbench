This is a schoolbook multiplication on base-10⁹ limbs. Each row's accumulator stays well inside `u64`, and at 20,000 digits (about 2,200 limbs per operand) the roughly 5 million limb products run instantly. The sign is the XOR of the operand signs, and zero is printed without a sign.

```rust
use std::io::{self, Read, Write};

const BASE: u64 = 1_000_000_000;

fn parse(s: &str) -> (bool, Vec<u64>) {
    let (neg, digits) = if let Some(rest) = s.strip_prefix('-') {
        (true, rest)
    } else {
        (false, s)
    };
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
    if limbs.is_empty() {
        limbs.push(0);
    }
    while limbs.len() > 1 && *limbs.last().unwrap() == 0 {
        limbs.pop();
    }
    (neg, limbs)
}

fn multiply(a: &[u64], b: &[u64]) -> Vec<u64> {
    let la = a.len();
    let lb = b.len();
    let mut res = vec![0u64; la + lb];
    for i in 0..la {
        let mut carry: u64 = 0;
        let ai = a[i];
        for j in 0..lb {
            let cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + lb] += carry;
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

    let (neg1, a) = parse(s1);
    let (neg2, b) = parse(s2);

    let res = multiply(&a, &b);
    let is_zero = res.len() == 1 && res[0] == 0;
    let neg = (neg1 != neg2) && !is_zero;

    let mut out = String::with_capacity(res.len() * 9 + 2);
    if neg {
        out.push('-');
    }
    let top = res.len() - 1;
    out.push_str(&format!("{}", res[top]));
    for i in (0..top).rev() {
        out.push_str(&format!("{:09}", res[i]));
    }
    out.push('\n');

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
    handle.flush().unwrap();
}
```