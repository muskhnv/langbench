This uses schoolbook multiplication on base-10^9 limbs. At 20,000 digits that is about 2,200 × 2,200 ≈ 5 million limb multiplications, well within limits. The sign is negative only when exactly one input is negative and the product is nonzero, so `-0` never appears.

```rust
use std::io::{self, Read, Write};

const BASE: u64 = 1_000_000_000;

fn to_limbs(s: &str) -> Vec<u64> {
    let bytes = s.as_bytes();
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
    limbs
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut tokens = input.split_whitespace();
    let a_tok = tokens.next().unwrap();
    let b_tok = tokens.next().unwrap();

    let a_neg = a_tok.starts_with('-');
    let b_neg = b_tok.starts_with('-');
    let a_digits = if a_neg { &a_tok[1..] } else { a_tok };
    let b_digits = if b_neg { &b_tok[1..] } else { b_tok };

    let a = to_limbs(a_digits);
    let b = to_limbs(b_digits);

    let n = a.len();
    let m = b.len();
    let mut res = vec![0u64; n + m];

    for i in 0..n {
        let ai = a[i];
        if ai == 0 {
            continue;
        }
        let mut carry: u64 = 0;
        for j in 0..m {
            let cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        // res[i + m] is zero at this point
        let mut k = i + m;
        while carry > 0 {
            let cur = res[k] + carry;
            res[k] = cur % BASE;
            carry = cur / BASE;
            k += 1;
        }
    }

    // Trim leading zeros
    let mut top = res.len();
    while top > 0 && res[top - 1] == 0 {
        top -= 1;
    }

    let mut out = String::new();
    if top == 0 {
        out.push('0');
    } else {
        let negative = a_neg != b_neg;
        if negative {
            out.push('-');
        }
        out.push_str(&res[top - 1].to_string());
        for idx in (0..top - 1).rev() {
            out.push_str(&format!("{:09}", res[idx]));
        }
    }

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    writeln!(handle, "{}", out).unwrap();
}
```