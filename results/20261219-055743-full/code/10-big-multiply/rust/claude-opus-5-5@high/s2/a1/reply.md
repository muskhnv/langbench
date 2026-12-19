The approach is schoolbook multiplication on base-10⁹ limbs.

**Size check.** 20 000 digits is about 2 223 limbs per number. That gives roughly 5 million limb multiplications, which is fast enough without Karatsuba or FFT.

**Parsing.** Read the two whitespace-separated tokens and strip an optional leading `-` from each. Split the digit string into 9-digit chunks starting from the right end. Store the chunks little-endian, lowest limb first.

**Multiplication.** For each limb `a[i]`, sweep over `b` and add `a[i]*b[j] + carry` into `res[i+j]`. After each step, keep only the low 9 digits in `res[i+j]` and carry the rest forward. This keeps every entry of `res` below 10⁹. The intermediate value is then below 10⁹ + (10⁹−1)² + carry, which fits comfortably in a `u64`.

**Output.**
- Drop leading zero limbs.
- If the result is zero, print `0` with no sign.
- Otherwise print `-` when exactly one input was negative.
- Print the top limb as is and every lower limb zero-padded to 9 digits.

```rust
use std::io::{self, Read, Write};

fn parse(s: &str) -> (bool, Vec<u64>) {
    let (neg, digits) = if let Some(r) = s.strip_prefix('-') { (true, r) } else { (false, s) };
    let bytes = digits.as_bytes();
    let mut limbs = Vec::new();
    let mut end = bytes.len();
    while end > 0 {
        let start = if end >= 9 { end - 9 } else { 0 };
        let mut v: u64 = 0;
        for &c in &bytes[start..end] {
            v = v * 10 + (c - b'0') as u64;
        }
        limbs.push(v);
        end = start;
    }
    (neg, limbs)
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_whitespace();
    let s1 = it.next().unwrap_or("0");
    let s2 = it.next().unwrap_or("0");
    let (n1, a) = parse(s1);
    let (n2, b) = parse(s2);
    const BASE: u64 = 1_000_000_000;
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
    let mut out = String::new();
    let zero = res.len() == 1 && res[0] == 0;
    if zero {
        out.push('0');
    } else {
        if n1 != n2 {
            out.push('-');
        }
        let n = res.len();
        out.push_str(&res[n - 1].to_string());
        for k in (0..n - 1).rev() {
            out.push_str(&format!("{:09}", res[k]));
        }
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```