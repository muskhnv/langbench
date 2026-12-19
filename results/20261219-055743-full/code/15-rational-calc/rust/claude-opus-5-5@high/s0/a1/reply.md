The program uses its own arbitrary-precision integers and keeps every value as an exact fraction. It never uses floating point.

**Number representation**
- An integer's absolute value is stored as base-2³² limbs. The sign is a separate flag.
- A value is a fraction n/d, always reduced to lowest terms, with d > 0 and no `-0`.

**Arithmetic**
- Multiplication is schoolbook.
- Division uses Knuth's Algorithm D.
- Decimal input and output are converted in chunks of 10⁹.

**GCD (Lehmer's algorithm)**
- Each step runs Euclid on the top 64 bits of both numbers and checks that each quotient is also correct for the full numbers.
- The accumulated cofactors are then applied to the full numbers in one linear pass, which removes about 30 bits per pass.
- When no quotient can be confirmed, it falls back to one full division step.
- Total cost is roughly quadratic in the number of digits, as the limits require.

**Parsing**
- Each line is tokenized and parsed into a syntax tree before anything is evaluated, so syntax errors are reported without changing variables.
- Evaluation then follows the required left-to-right, depth-first order and stops at the first error.
- For `^`, the checks run in the required order: non-integer exponent, then exponent too large, then division by zero.

```rust
use std::io::*;
use std::cmp::Ordering;
use std::collections::HashMap;

type Mag = Vec<u32>;

fn trim(a: &mut Mag) { while a.last() == Some(&0) { a.pop(); } }
fn cmp_mag(a: &[u32], b: &[u32]) -> Ordering {
    if a.len() != b.len() { return a.len().cmp(&b.len()); }
    for i in (0..a.len()).rev() { if a[i] != b[i] { return a[i].cmp(&b[i]); } }
    Ordering::Equal
}
fn add_mag(a: &[u32], b: &[u32]) -> Mag {
    let (a, b) = if a.len() >= b.len() { (a, b) } else { (b, a) };
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut c = 0u64;
    for i in 0..a.len() {
        let s = a[i] as u64 + if i < b.len() { b[i] as u64 } else { 0 } + c;
        r.push(s as u32); c = s >> 32;
    }
    if c > 0 { r.push(c as u32); }
    r
}
fn sub_mag(a: &[u32], b: &[u32]) -> Mag {
    let mut r = Vec::with_capacity(a.len());
    let mut br = 0i64;
    for i in 0..a.len() {
        let t = a[i] as i64 - br - if i < b.len() { b[i] as i64 } else { 0 };
        if t < 0 { r.push((t + (1i64 << 32)) as u32); br = 1; } else { r.push(t as u32); br = 0; }
    }
    trim(&mut r); r
}
fn mul_small(a: &[u32], m: u64) -> Mag {
    if m == 0 || a.is_empty() { return vec![]; }
    let mut r = Vec::with_capacity(a.len() + 2);
    let mut c: u128 = 0;
    for &x in a { let p = x as u128 * m as u128 + c; r.push(p as u32); c = p >> 32; }
    while c > 0 { r.push(c as u32); c >>= 32; }
    r
}
fn add_small(a: &mut Mag, m: u32) {
    let mut c = m as u64; let mut i = 0;
    while c > 0 {
        if i == a.len() { a.push(0); }
        let s = a[i] as u64 + c; a[i] = s as u32; c = s >> 32; i += 1;
    }
}
fn mul_mag(a: &[u32], b: &[u32]) -> Mag {
    if a.is_empty() || b.is_empty() { return vec![]; }
    let mut r = vec![0u32; a.len() + b.len()];
    for i in 0..a.len() {
        let ai = a[i] as u64; let mut c = 0u64;
        if ai == 0 { continue; }
        for j in 0..b.len() {
            let t = r[i + j] as u64 + ai * b[j] as u64 + c;
            r[i + j] = t as u32; c = t >> 32;
        }
        r[i + b.len()] = c as u32;
    }
    trim(&mut r); r
}
fn divmod_small(a: &[u32], m: u32) -> (Mag, u32) {
    let mut q = vec![0u32; a.len()]; let mut r = 0u64;
    for i in (0..a.len()).rev() {
        let cur = (r << 32) | a[i] as u64;
        q[i] = (cur / m as u64) as u32; r = cur % m as u64;
    }
    trim(&mut q); (q, r as u32)
}
fn shl_bits(a: &[u32], s: u32) -> Mag {
    let mut r = Vec::with_capacity(a.len() + 1);
    if s == 0 { r.extend_from_slice(a); r.push(0); return r; }
    let mut c = 0u32;
    for &x in a { r.push((x << s) | c); c = x >> (32 - s); }
    r.push(c); r
}
fn divmod(a: &[u32], b: &[u32]) -> (Mag, Mag) {
    if cmp_mag(a, b) == Ordering::Less { return (vec![], a.to_vec()); }
    if b.len() == 1 {
        let (q, r) = divmod_small(a, b[0]);
        return (q, if r == 0 { vec![] } else { vec![r] });
    }
    let s = b.last().unwrap().leading_zeros();
    let mut bn = shl_bits(b, s); bn.pop();
    let mut an = shl_bits(a, s);
    let n = bn.len(); let m = a.len() - n;
    let mut q = vec![0u32; m + 1];
    let bt = 1u64 << 32;
    for j in (0..=m).rev() {
        let num = ((an[j + n] as u64) << 32) | an[j + n - 1] as u64;
        let mut qhat = num / bn[n - 1] as u64;
        let mut rhat = num % bn[n - 1] as u64;
        while qhat >= bt || qhat * bn[n - 2] as u64 > ((rhat << 32) | an[j + n - 2] as u64) {
            qhat -= 1; rhat += bn[n - 1] as u64;
            if rhat >= bt { break; }
        }
        let mut borrow: i64 = 0; let mut carry: u64 = 0;
        for i in 0..n {
            let p = qhat * bn[i] as u64 + carry;
            carry = p >> 32;
            let t = an[i + j] as i64 - borrow - (p & 0xffffffff) as i64;
            an[i + j] = t as u32;
            borrow = if t < 0 { 1 } else { 0 };
        }
        let t = an[j + n] as i64 - borrow - carry as i64;
        an[j + n] = t as u32;
        if t < 0 {
            qhat -= 1;
            let mut c: u64 = 0;
            for i in 0..n {
                let sm = an[i + j] as u64 + bn[i] as u64 + c;
                an[i + j] = sm as u32; c = sm >> 32;
            }
            an[j + n] = (an[j + n] as u64).wrapping_add(c) as u32;
        }
        q[j] = qhat as u32;
    }
    trim(&mut q);
    let mut r = vec![0u32; n];
    if s == 0 { r.copy_from_slice(&an[0..n]); } else {
        for i in 0..n {
            let hi = if i + 1 < an.len() { an[i + 1] } else { 0 };
            r[i] = (an[i] >> s) | (hi << (32 - s));
        }
    }
    trim(&mut r);
    (q, r)
}
fn bitlen(a: &[u32]) -> usize { if a.is_empty() { 0 } else { (a.len() - 1) * 32 + 32 - a.last().unwrap().leading_zeros() as usize } }
fn extract64(a: &[u32], shift: usize) -> u64 {
    let w = shift / 32; let o = shift % 32;
    let g = |i: usize| -> u128 { if i < a.len() { a[i] as u128 } else { 0 } };
    let v = g(w) | (g(w + 1) << 32) | (g(w + 2) << 64);
    (v >> o) as u64
}
fn to_u64(a: &[u32]) -> u64 {
    let mut r = 0u64;
    for i in (0..a.len()).rev() { r = (r << 32) | a[i] as u64; }
    r
}
fn from_u64(x: u64) -> Mag { let mut r = vec![x as u32, (x >> 32) as u32]; trim(&mut r); r }
fn lincomb(u: &[u32], v: &[u32], a: i128, b: i128) -> Mag {
    if a >= 0 {
        let p = mul_small(u, a as u64); let q = mul_small(v, (-b) as u64);
        sub_mag(&p, &q)
    } else {
        let p = mul_small(v, b as u64); let q = mul_small(u, (-a) as u64);
        sub_mag(&p, &q)
    }
}
fn gcd(a: &[u32], b: &[u32]) -> Mag {
    let mut u = a.to_vec(); let mut v = b.to_vec();
    if cmp_mag(&u, &v) == Ordering::Less { std::mem::swap(&mut u, &mut v); }
    loop {
        if v.is_empty() { return u; }
        if u.len() <= 2 {
            let mut x = to_u64(&u); let mut y = to_u64(&v);
            while y != 0 { let t = x % y; x = y; y = t; }
            return from_u64(x);
        }
        let nb = bitlen(&u); let shift = nb - 64;
        let mut x = extract64(&u, shift) as i128;
        let mut y = extract64(&v, shift) as i128;
        let (mut a, mut b, mut c, mut d) = (1i128, 0i128, 0i128, 1i128);
        let lim = 1i128 << 62;
        loop {
            if y + c == 0 || y + d == 0 { break; }
            let q = (x + a) / (y + c);
            let q2 = (x + b) / (y + d);
            if q != q2 { break; }
            let t1 = a - q * c; let t2 = b - q * d;
            if t1.abs() > lim || t2.abs() > lim { break; }
            a = c; c = t1; b = d; d = t2;
            let t = x - q * y; x = y; y = t;
        }
        if b == 0 {
            let (_, r) = divmod(&u, &v); u = v; v = r;
        } else {
            let nu = lincomb(&u, &v, a, b);
            let nv = lincomb(&u, &v, c, d);
            u = nu; v = nv;
        }
    }
}
fn pow_mag(a: &[u32], mut e: u32) -> Mag {
    let mut r: Mag = vec![1]; let mut b = a.to_vec();
    while e > 0 {
        if e & 1 == 1 { r = mul_mag(&r, &b); }
        e >>= 1;
        if e > 0 { b = mul_mag(&b, &b); }
    }
    r
}
fn parse_dec(s: &[u8]) -> Mag {
    let mut r: Mag = vec![];
    let mut i = 0; let first = if s.len() % 9 == 0 { 9 } else { s.len() % 9 };
    let mut len = first;
    while i < s.len() {
        let mut v = 0u32;
        for k in 0..len { v = v * 10 + (s[i + k] - b'0') as u32; }
        r = mul_small(&r, 10u64.pow(len as u32));
        add_small(&mut r, v);
        i += len; len = 9;
    }
    trim(&mut r); r
}
fn to_dec(a: &[u32]) -> String {
    if a.is_empty() { return "0".to_string(); }
    let mut parts = vec![]; let mut cur = a.to_vec();
    while !cur.is_empty() { let (q, r) = divmod_small(&cur, 1_000_000_000); parts.push(r); cur = q; }
    let mut s = format!("{}", parts.last().unwrap());
    for i in (0..parts.len() - 1).rev() { s.push_str(&format!("{:09}", parts[i])); }
    s
}

#[derive(Clone)]
struct Rat { neg: bool, n: Mag, d: Mag }
fn zero() -> Rat { Rat { neg: false, n: vec![], d: vec![1] } }
fn make(neg: bool, n: Mag, d: Mag) -> Rat {
    if n.is_empty() { return zero(); }
    let g = gcd(&n, &d);
    if g.len() == 1 && g[0] == 1 { Rat { neg, n, d } } else {
        Rat { neg, n: divmod(&n, &g).0, d: divmod(&d, &g).0 }
    }
}
fn int_rat(neg: bool, m: Mag) -> Rat { Rat { neg: neg && !m.is_empty(), n: m, d: vec![1] } }
fn add(x: &Rat, y: &Rat) -> Rat {
    let p = mul_mag(&x.n, &y.d); let q = mul_mag(&y.n, &x.d);
    let d = mul_mag(&x.d, &y.d);
    if x.neg == y.neg { make(x.neg, add_mag(&p, &q), d) }
    else if cmp_mag(&p, &q) != Ordering::Less { make(x.neg, sub_mag(&p, &q), d) }
    else { make(y.neg, sub_mag(&q, &p), d) }
}
fn negr(x: &Rat) -> Rat { let mut r = x.clone(); if !r.n.is_empty() { r.neg = !r.neg; } r }

#[derive(Clone, PartialEq)]
enum Tok { Num(Vec<u8>, Option<Vec<u8>>), Name(String), Op(u8) }
enum Expr { Num(Rat), Var(String), Neg(Box<Expr>), Bin(u8, Box<Expr>, Box<Expr>), Func(String, Box<Expr>) }
const FUNCS: [&str; 6] = ["floor", "ceil", "round", "abs", "num", "den"];

fn tokenize(s: &[u8]) -> Option<Vec<Tok>> {
    let mut t = vec![]; let mut i = 0;
    while i < s.len() {
        let c = s[i];
        if c == b' ' || c == b'\t' { i += 1; continue; }
        if c.is_ascii_digit() {
            let st = i; while i < s.len() && s[i].is_ascii_digit() { i += 1; }
            let ip = s[st..i].to_vec();
            let mut fp = None;
            if i + 1 < s.len() && s[i] == b'.' && s[i + 1].is_ascii_digit() {
                i += 1; let st2 = i;
                while i < s.len() && s[i].is_ascii_digit() { i += 1; }
                fp = Some(s[st2..i].to_vec());
            }
            t.push(Tok::Num(ip, fp));
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < s.len() && (s[i].is_ascii_alphanumeric() || s[i] == b'_') { i += 1; }
            t.push(Tok::Name(String::from_utf8(s[st..i].to_vec()).unwrap()));
        } else if b"+-*/^()=:".contains(&c) { t.push(Tok::Op(c)); i += 1; }
        else { return None; }
    }
    Some(t)
}

struct P<'a> { t: &'a [Tok], i: usize }
impl<'a> P<'a> {
    fn is_op(&self, c: u8) -> bool { self.i < self.t.len() && self.t[self.i] == Tok::Op(c) }
    fn expr(&mut self) -> Option<Expr> {
        let mut l = self.term()?;
        while self.is_op(b'+') || self.is_op(b'-') {
            let op = if self.is_op(b'+') { b'+' } else { b'-' }; self.i += 1;
            let r = self.term()?; l = Expr::Bin(op, Box::new(l), Box::new(r));
        }
        Some(l)
    }
    fn term(&mut self) -> Option<Expr> {
        let mut l = self.factor()?;
        while self.is_op(b'*') || self.is_op(b'/') {
            let op = if self.is_op(b'*') { b'*' } else { b'/' }; self.i += 1;
            let r = self.factor()?; l = Expr::Bin(op, Box::new(l), Box::new(r));
        }
        Some(l)
    }
    fn factor(&mut self) -> Option<Expr> {
        if self.is_op(b'-') { self.i += 1; let f = self.factor()?; return Some(Expr::Neg(Box::new(f))); }
        let a = self.atom()?;
        if self.is_op(b'^') { self.i += 1; let f = self.factor()?; return Some(Expr::Bin(b'^', Box::new(a), Box::new(f))); }
        Some(a)
    }
    fn atom(&mut self) -> Option<Expr> {
        if self.i >= self.t.len() { return None; }
        let tok = self.t[self.i].clone(); self.i += 1;
        match tok {
            Tok::Num(ip, fp) => {
                let mut digits = ip.clone(); let mut fl = 0;
                if let Some(f) = fp { fl = f.len(); digits.extend_from_slice(&f); }
                Some(Expr::Num(make(false, parse_dec(&digits), pow_mag(&[10], fl as u32))))
            }
            Tok::Name(n) => {
                if FUNCS.contains(&n.as_str()) {
                    if !self.is_op(b'(') { return None; } self.i += 1;
                    let e = self.expr()?;
                    if !self.is_op(b')') { return None; } self.i += 1;
                    Some(Expr::Func(n, Box::new(e)))
                } else { Some(Expr::Var(n)) }
            }
            Tok::Op(b'(') => {
                let e = self.expr()?;
                if !self.is_op(b')') { return None; } self.i += 1;
                Some(e)
            }
            _ => None,
        }
    }
}

fn eval(e: &Expr, vars: &HashMap<String, Rat>) -> Result<Rat, String> {
    match e {
        Expr::Num(r) => Ok(r.clone()),
        Expr::Var(n) => vars.get(n).cloned().ok_or_else(|| format!("undefined variable {}", n)),
        Expr::Neg(x) => Ok(negr(&eval(x, vars)?)),
        Expr::Bin(op, a, b) => {
            let x = eval(a, vars)?; let y = eval(b, vars)?;
            match op {
                b'+' => Ok(add(&x, &y)),
                b'-' => Ok(add(&x, &negr(&y))),
                b'*' => Ok(make(x.neg != y.neg, mul_mag(&x.n, &y.n), mul_mag(&x.d, &y.d))),
                b'/' => {
                    if y.n.is_empty() { return Err("division by zero".into()); }
                    Ok(make(x.neg != y.neg, mul_mag(&x.n, &y.d), mul_mag(&x.d, &y.n)))
                }
                _ => {
                    if !(y.d.len() == 1 && y.d[0] == 1) { return Err("non-integer exponent".into()); }
                    if y.n.len() > 1 || (y.n.len() == 1 && y.n[0] > 1000) { return Err("exponent too large".into()); }
                    let k = if y.n.is_empty() { 0 } else { y.n[0] };
                    if y.neg && x.n.is_empty() { return Err("division by zero".into()); }
                    if k == 0 { return Ok(int_rat(false, vec![1])); }
                    let n = pow_mag(&x.n, k); let d = pow_mag(&x.d, k);
                    let neg = x.neg && k % 2 == 1;
                    if n.is_empty() { return Ok(zero()); }
                    if y.neg { Ok(Rat { neg, n: d, d: n }) } else { Ok(Rat { neg, n, d }) }
                }
            }
        }
        Expr::Func(f, a) => {
            let x = eval(a, vars)?;
            match f.as_str() {
                "abs" => Ok(Rat { neg: false, n: x.n, d: x.d }),
                "num" => Ok(Rat { neg: x.neg, n: x.n, d: vec![1] }),
                "den" => Ok(int_rat(false, x.d)),
                "round" => {
                    let m = divmod(&add_mag(&mul_small(&x.n, 2), &x.d), &mul_small(&x.d, 2)).0;
                    Ok(int_rat(x.neg, m))
                }
                _ => {
                    let (q, r) = divmod(&x.n, &x.d);
                    let up = |q: &Mag| if r.is_empty() { q.clone() } else { add_mag(q, &[1]) };
                    if f == "floor" {
                        if x.neg { Ok(int_rat(true, up(&q))) } else { Ok(int_rat(false, q)) }
                    } else if x.neg { Ok(int_rat(true, q)) } else { Ok(int_rat(false, up(&q))) }
                }
            }
        }
    }
}

fn fmt_rat(r: &Rat) -> String {
    let mut s = String::new();
    if r.neg { s.push('-'); }
    s.push_str(&to_dec(&r.n));
    if !(r.d.len() == 1 && r.d[0] == 1) { s.push('/'); s.push_str(&to_dec(&r.d)); }
    s
}
fn fmt_places(r: &Rat, k: u32) -> String {
    let p = mul_mag(&r.n, &pow_mag(&[10], k));
    let m = divmod(&add_mag(&mul_small(&p, 2), &r.d), &mul_small(&r.d, 2)).0;
    let mut ds = to_dec(&m);
    let mut s = String::new();
    if r.neg && !m.is_empty() { s.push('-'); }
    let k = k as usize;
    if k > 0 {
        while ds.len() < k + 1 { ds.insert(0, '0'); }
        let sp = ds.len() - k;
        s.push_str(&ds[..sp]); s.push('.'); s.push_str(&ds[sp..]);
    } else { s.push_str(&ds); }
    s
}

fn process(line: &[u8], vars: &mut HashMap<String, Rat>) -> String {
    let toks = match tokenize(line) { Some(t) => t, None => return "ERROR syntax".into() };
    let mut assign: Option<String> = None;
    let mut start = 0;
    if toks.len() >= 2 {
        if let Tok::Name(n) = &toks[0] {
            if !FUNCS.contains(&n.as_str()) && toks[1] == Tok::Op(b'=') { assign = Some(n.clone()); start = 2; }
        }
    }
    let mut p = P { t: &toks, i: start };
    let e = match p.expr() { Some(e) => e, None => return "ERROR syntax".into() };
    let mut places: Option<u32> = None;
    if p.i < toks.len() {
        if assign.is_some() || !p.is_op(b':') { return "ERROR syntax".into(); }
        p.i += 1;
        if p.i + 1 != toks.len() { return "ERROR syntax".into(); }
        match &toks[p.i] {
            Tok::Num(ip, None) => {
                let mut j = 0; while j < ip.len() && ip[j] == b'0' { j += 1; }
                let rest = &ip[j..];
                if rest.len() > 3 { return "ERROR syntax".into(); }
                let mut v = 0u32; for &c in rest { v = v * 10 + (c - b'0') as u32; }
                if v > 100 { return "ERROR syntax".into(); }
                places = Some(v);
            }
            _ => return "ERROR syntax".into(),
        }
    }
    match eval(&e, vars) {
        Err(m) => format!("ERROR {}", m),
        Ok(v) => {
            let out = match places { Some(k) => fmt_places(&v, k), None => fmt_rat(&v) };
            if let Some(n) = assign { vars.insert(n, v); }
            out
        }
    }
}

fn main() {
    let mut inp = Vec::new();
    stdin().read_to_end(&mut inp).unwrap();
    let mut vars: HashMap<String, Rat> = HashMap::new();
    let mut out = String::new();
    for line in inp.split(|&c| c == b'\n') {
        if line.iter().all(|&c| c == b' ' || c == b'\t') { continue; }
        out.push_str(&process(line, &mut vars));
        out.push('\n');
    }
    stdout().write_all(out.as_bytes()).unwrap();
}
```