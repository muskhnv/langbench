The approach is schoolbook multiplication on base 10^9 limbs, which is fast enough at this size.

1. **Splitting into limbs.** Each number is cut into 9-digit chunks, starting from the right. With up to 20 000 digits, that gives about 2 223 limbs per number.
2. **Multiplying.** Every pair of limbs is multiplied, about 5 million products in total.
3. **Carrying without overflow.** For each limb of the first number, I loop over the limbs of the second, adding the product to the result limb. I carry immediately. The intermediate value is at most (10^9 − 1) + (10^9 − 1)² + carry, which is about 10^18. That fits comfortably in a `u64`, whose maximum is about 1.8·10^19.
4. **Sign.** The result is negative only when the signs differ and the product is nonzero. This avoids printing `-0`.
5. **Printing.** I drop leading zero limbs. The top limb is printed as-is, and every remaining limb is zero-padded to 9 digits.

```rust
use std::io::{self, Read, Write};

const BASE: u64 = 1_000_000_000;

fn parse(s: &str) -> (bool, Vec<u64>) {
    let (neg, digits) = if let Some(rest) = s.strip_prefix('-') {
        (true, rest)
    } else if let Some(rest) = s.strip_prefix('+') {
        (false, rest)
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
    (neg, limbs)
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_whitespace();
    let a = it.next().unwrap_or("0");
    let b = it.next().unwrap_or("0");
    let (na, la) = parse(a);
    let (nb, lb) = parse(b);

    let mut res = vec![0u64; la.len() + lb.len() + 1];
    for i in 0..la.len() {
        let ai = la[i];
        if ai == 0 {
            continue;
        }
        let mut carry: u64 = 0;
        for j in 0..lb.len() {
            let cur = res[i + j] + ai * lb[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        let mut k = i + lb.len();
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
    let is_zero = res.len() == 1 && res[0] == 0;
    let mut out = String::with_capacity(res.len() * 9 + 2);
    if !is_zero && (na != nb) {
        out.push('-');
    }
    let n = res.len();
    out.push_str(&res[n - 1].to_string());
    for k in (0..n - 1).rev() {
        out.push_str(&format!("{:09}", res[k]));
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```