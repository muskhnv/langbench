The approach is schoolbook multiplication on base-10⁹ limbs.

1. **Parsing.** Trim each line and strip an optional leading `-`. Then cut the digits from the right into 9-digit chunks, stored least-significant first. A 20 000-digit number becomes about 2 223 limbs.
2. **Multiplication.** Use the standard O(n·m) algorithm, which is about 5 million limb products. Carries are propagated within each row, so every intermediate value stays below `1e9 + 1e18 + 1e9`. That fits comfortably in `u64`.
3. **Output.**
   - Remove leading zero limbs.
   - Print the most significant limb unpadded and every other limb zero-padded to 9 digits.
   - Add a `-` only if exactly one input was negative and the product is nonzero. This avoids printing `-0`.

```rust
use std::io::{self, Read};

const BASE: u64 = 1_000_000_000;

fn parse(s: &str) -> (bool, Vec<u64>) {
    let s = s.trim();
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
        for &b in &bytes[start..end] {
            v = v * 10 + (b - b'0') as u64;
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
    let a_s = it.next().unwrap_or("0");
    let b_s = it.next().unwrap_or("0");
    let (na, a) = parse(a_s);
    let (nb, b) = parse(b_s);

    let mut res = vec![0u64; a.len() + b.len() + 1];
    for i in 0..a.len() {
        let ai = a[i];
        if ai == 0 {
            continue;
        }
        let mut carry: u64 = 0;
        for j in 0..b.len() {
            let cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        let mut k = i + b.len();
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
    println!("{}", out);
}
```