The program parses and type-checks each whole line before evaluating it. Values are exact rationals kept in lowest terms, built on a small arbitrary-precision unsigned integer type.

**Big integers**
- Each integer is stored as base 2^32 limbs.
- Multiplication is schoolbook, which is fast enough at 2000 digits.
- Division uses Knuth's Algorithm D.

**GCD (the performance-critical part)**
- Lehmer's algorithm takes the top 64 bits of both operands. It runs a few Euclid steps on those bits in native `i128`, and accepts a step only while both quotient bounds agree.
- It then applies the combined cofactors to the full numbers with a single linear-combination pass.
- If no step was accepted, it falls back to one full division step.
- Each outer step removes about 30 bits at linear cost, so a 2000-digit GCD is roughly quadratic.

**Parsing and evaluation**
- The tokenizer rejects any invalid character. It reads a number's `.` only when a digit follows it.
- A recursive-descent parser follows the grammar exactly:
  - unary minus sits between `^` and `* /`;
  - `^` is right-associative, and its exponent is parsed as a `factor`, so `2^-3` and `2^--2` work.
- Evaluation is left-to-right and depth-first, and the first error stops the line.
- For `^`, the checks run in the required order: non-integer exponent, then `|b| > 1000`, then `0` to a negative power.
- Powers need no reduction, because a base in lowest terms raised to a power stays in lowest terms.

**`: K` output**
- The integer printed is `(2·|n|·10^K + d) / (2d)`, which rounds exact halves away from zero.
- The `-` sign is shown only when that rounded value is nonzero.

```rust
use std::cmp::Ordering;
use std::collections::HashMap;
use std::io::{self, Read, Write};

type B = Vec<u32>;

fn norm(v: &mut B) { while let Some(&0) = v.last() { v.pop(); } }
fn cmpb(a: &[u32], b: &[u32]) -> Ordering {
    if a.len() != b.len() { return a.len().cmp(&b.len()); }
    for i in (0..a.len()).rev() { if a[i] != b[i] { return a[i].cmp(&b[i]); } }
    Ordering::Equal
}
fn addb(a: &[u32], b: &[u32]) -> B {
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
fn subb(a: &[u32], b: &[u32]) -> B {
    let mut r = Vec::with_capacity(a.len());
    let mut br = 0i64;
    for i in 0..a.len() {
        let t = a[i] as i64 - if i < b.len() { b[i] as i64 } else { 0 } - br;
        if t < 0 { r.push((t + (1i64 << 32)) as u32); br = 1; } else { r.push(t as u32); br = 0; }
    }
    norm(&mut r); r
}
fn mulb(a: &[u32], b: &[u32]) -> B {
    if a.is_empty() || b.is_empty() { return vec![]; }
    let mut r = vec![0u32; a.len() + b.len()];
    for i in 0..a.len() {
        let ai = a[i] as u64; if ai == 0 { continue; }
        let mut c = 0u64;
        for j in 0..b.len() {
            let t = r[i + j] as u64 + ai * b[j] as u64 + c;
            r[i + j] = t as u32; c = t >> 32;
        }
        r[i + b.len()] = c as u32;
    }
    norm(&mut r); r
}
fn mul_small(a: &[u32], m: u32, add: u32) -> B {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut c = add as u64;
    for &x in a { let t = x as u64 * m as u64 + c; r.push(t as u32); c = t >> 32; }
    if c > 0 { r.push(c as u32); }
    norm(&mut r); r
}
fn divmod_small(a: &[u32], d: u32) -> (B, u32) {
    let mut q = vec![0u32; a.len()];
    let mut rem = 0u64; let d = d as u64;
    for i in (0..a.len()).rev() {
        let cur = (rem << 32) | a[i] as u64;
        q[i] = (cur / d) as u32; rem = cur % d;
    }
    norm(&mut q); (q, rem as u32)
}
fn shl_bits(a: &[u32], s: u32) -> B {
    let mut r = Vec::with_capacity(a.len() + 1);
    if s == 0 { r.extend_from_slice(a); r.push(0); return r; }
    let mut c = 0u32;
    for &x in a { r.push((x << s) | c); c = x >> (32 - s); }
    r.push(c); r
}
fn divmod(a: &[u32], b: &[u32]) -> (B, B) {
    if cmpb(a, b) == Ordering::Less { return (vec![], a.to_vec()); }
    if b.len() == 1 {
        let (q, r) = divmod_small(a, b[0]);
        return (q, if r == 0 { vec![] } else { vec![r] });
    }
    let s = b[b.len() - 1].leading_zeros();
    let mut bn = shl_bits(b, s); bn.pop();
    let mut an = shl_bits(a, s);
    let n = bn.len(); let m = an.len() - n;
    let mut q = vec![0u32; m];
    let btop = bn[n - 1] as u64; let bsec = bn[n - 2] as u64;
    for j in (0..m).rev() {
        let num = ((an[j + n] as u64) << 32) | an[j + n - 1] as u64;
        let mut qhat = num / btop; let mut rhat = num % btop;
        while qhat >= (1u64 << 32) || qhat * bsec > ((rhat << 32) | an[j + n - 2] as u64) {
            qhat -= 1; rhat += btop;
            if rhat >= (1u64 << 32) { break; }
        }
        let mut borrow = 0i64; let mut carry = 0u64;
        for i in 0..n {
            let p = qhat * bn[i] as u64 + carry;
            carry = p >> 32;
            let t = an[i + j] as i64 - borrow - (p as u32) as i64;
            an[i + j] = t as u32;
            borrow = if t < 0 { 1 } else { 0 };
        }
        let t = an[j + n] as i64 - borrow - carry as i64;
        an[j + n] = t as u32;
        if t < 0 {
            qhat -= 1;
            let mut c = 0u64;
            for i in 0..n {
                let s2 = an[i + j] as u64 + bn[i] as u64 + c;
                an[i + j] = s2 as u32; c = s2 >> 32;
            }
            an[j + n] = an[j + n].wrapping_add(c as u32);
        }
        q[j] = qhat as u32;
    }
    let mut r = vec![0u32; n];
    for i in 0..n {
        if s == 0 { r[i] = an[i]; } else {
            let hi = if i + 1 < n { an[i + 1] << (32 - s) } else { 0 };
            r[i] = (an[i] >> s) | hi;
        }
    }
    norm(&mut q); norm(&mut r);
    (q, r)
}
fn bitlen(a: &[u32]) -> usize { if a.is_empty() { 0 } else { (a.len() - 1) * 32 + 32 - a[a.len() - 1].leading_zeros() as usize } }
fn top64(a: &[u32], shift: usize) -> u64 {
    let li = shift / 32; let bo = shift % 32;
    let mut acc: u128 = 0;
    for k in (0..3).rev() { acc <<= 32; if li + k < a.len() { acc |= a[li + k] as u128; } }
    (acc >> bo) as u64
}
fn lin(a: &[u32], b: &[u32], x: i128, y: i128) -> B {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut c: i128 = 0;
    for i in 0..a.len() {
        let bi = if i < b.len() { b[i] as i128 } else { 0 };
        let t = x * a[i] as i128 + y * bi + c;
        r.push(t as u32); c = t >> 32;
    }
    while c > 0 { r.push(c as u32); c >>= 32; }
    norm(&mut r); r
}
fn to_u64(a: &[u32]) -> u64 { let mut v = 0u64; for i in (0..a.len()).rev() { v = (v << 32) | a[i] as u64; } v }
fn from_u64(x: u64) -> B { let mut v = vec![x as u32, (x >> 32) as u32]; norm(&mut v); v }
fn gcd(x: &[u32], y: &[u32]) -> B {
    let (mut a, mut b) = if cmpb(x, y) != Ordering::Less { (x.to_vec(), y.to_vec()) } else { (y.to_vec(), x.to_vec()) };
    loop {
        if b.is_empty() { return a; }
        if a.len() <= 2 {
            let mut p = to_u64(&a); let mut q = to_u64(&b);
            while q != 0 { let t = p % q; p = q; q = t; }
            return from_u64(p);
        }
        let sh = bitlen(&a) - 64;
        let mut uh = top64(&a, sh) as i128; let mut vh = top64(&b, sh) as i128;
        let (mut ca, mut cb, mut cc, mut cd) = (1i128, 0i128, 0i128, 1i128);
        loop {
            let d1 = vh + cc; let d2 = vh + cd;
            if d1 <= 0 || d2 <= 0 { break; }
            let n1 = uh + ca; let n2 = uh + cb;
            if n1 < 0 || n2 < 0 { break; }
            let q = n1 / d1;
            if q != n2 / d2 { break; }
            let t = ca - q * cc; ca = cc; cc = t;
            let t = cb - q * cd; cb = cd; cd = t;
            let t = uh - q * vh; uh = vh; vh = t;
        }
        if cb == 0 {
            let (_, r) = divmod(&a, &b); a = b; b = r;
        } else {
            let na = lin(&a, &b, ca, cb); let nb = lin(&a, &b, cc, cd);
            a = na; b = nb;
        }
    }
}
fn to_dec(a: &[u32]) -> String {
    if a.is_empty() { return "0".to_string(); }
    let mut parts = vec![]; let mut cur = a.to_vec();
    while !cur.is_empty() { let (q, r) = divmod_small(&cur, 1_000_000_000); parts.push(r); cur = q; }
    let mut s = format!("{}", parts[parts.len() - 1]);
    for i in (0..parts.len() - 1).rev() { s.push_str(&format!("{:09}", parts[i])); }
    s
}
fn powb(a: &[u32], mut e: u64) -> B {
    let mut res = vec![1u32]; let mut b = a.to_vec();
    while e > 0 {
        if e & 1 == 1 { res = mulb(&res, &b); }
        e >>= 1;
        if e > 0 { b = mulb(&b, &b); }
    }
    res
}

#[derive(Clone)]
struct Rat { neg: bool, n: B, d: B }
fn zero() -> Rat { Rat { neg: false, n: vec![], d: vec![1] } }
fn make(neg: bool, n: B, d: B) -> Rat {
    if n.is_empty() { return zero(); }
    if d.len() == 1 && d[0] == 1 { return Rat { neg, n, d }; }
    let g = gcd(&n, &d);
    if g.len() == 1 && g[0] == 1 { return Rat { neg, n, d }; }
    Rat { neg, n: divmod(&n, &g).0, d: divmod(&d, &g).0 }
}
fn from_int(neg: bool, m: B) -> Rat { if m.is_empty() { zero() } else { Rat { neg, n: m, d: vec![1] } } }
fn sadd(an: bool, a: &B, bn: bool, b: &B) -> (bool, B) {
    if an == bn { (an, addb(a, b)) } else {
        match cmpb(a, b) {
            Ordering::Greater => (an, subb(a, b)),
            Ordering::Less => (bn, subb(b, a)),
            Ordering::Equal => (false, vec![]),
        }
    }
}
fn radd(x: &Rat, y: &Rat) -> Rat {
    let p = mulb(&x.n, &y.d); let q = mulb(&y.n, &x.d);
    let (s, n) = sadd(x.neg, &p, y.neg, &q);
    make(s, n, mulb(&x.d, &y.d))
}
fn rneg(mut r: Rat) -> Rat { if !r.n.is_empty() { r.neg = !r.neg; } r }
fn is_one(b: &B) -> bool { b.len() == 1 && b[0] == 1 }

fn fmt(r: &Rat) -> String {
    let mut s = String::new();
    if r.neg { s.push('-'); }
    s.push_str(&to_dec(&r.n));
    if !is_one(&r.d) { s.push('/'); s.push_str(&to_dec(&r.d)); }
    s
}
fn fixed(r: &Rat, k: usize) -> String {
    let t = powb(&[10], k as u64);
    let num = addb(&mul_small(&mulb(&r.n, &t), 2, 0), &r.d);
    let den = mul_small(&r.d, 2, 0);
    let m = divmod(&num, &den).0;
    let mut s = to_dec(&m);
    if k > 0 {
        while s.len() < k + 1 { s.insert(0, '0'); }
        let p = s.len() - k;
        s = format!("{}.{}", &s[..p], &s[p..]);
    }
    if r.neg && !m.is_empty() { s.insert(0, '-'); }
    s
}

#[derive(Clone, PartialEq)]
enum Tok { Num(String, String, bool), Name(String), Op(char) }
const FUNCS: [&str; 6] = ["floor", "ceil", "round", "abs", "num", "den"];

fn tokenize(line: &str) -> Option<Vec<Tok>> {
    let c: Vec<char> = line.chars().collect();
    let mut i = 0; let mut v = vec![];
    while i < c.len() {
        let ch = c[i];
        if ch == ' ' || ch == '\t' { i += 1; continue; }
        if ch.is_ascii_digit() {
            let st = i;
            while i < c.len() && c[i].is_ascii_digit() { i += 1; }
            let ip: String = c[st..i].iter().collect();
            if i + 1 < c.len() && c[i] == '.' && c[i + 1].is_ascii_digit() {
                i += 1; let fs = i;
                while i < c.len() && c[i].is_ascii_digit() { i += 1; }
                let fp: String = c[fs..i].iter().collect();
                v.push(Tok::Num(ip, fp, true));
            } else { v.push(Tok::Num(ip, String::new(), false)); }
            continue;
        }
        if ch.is_ascii_alphabetic() || ch == '_' {
            let st = i;
            while i < c.len() && (c[i].is_ascii_alphanumeric() || c[i] == '_') { i += 1; }
            v.push(Tok::Name(c[st..i].iter().collect()));
            continue;
        }
        if "+-*/^()=:".contains(ch) { v.push(Tok::Op(ch)); i += 1; continue; }
        return None;
    }
    Some(v)
}

enum Ex { Num(Rat), Var(String), Neg(Box<Ex>), Bin(char, Box<Ex>, Box<Ex>), Pow(Box<Ex>, Box<Ex>), Fn(String, Box<Ex>) }

struct P { t: Vec<Tok>, p: usize }
impl P {
    fn peek_op(&self, c: char) -> bool { self.p < self.t.len() && self.t[self.p] == Tok::Op(c) }
    fn expr(&mut self) -> Option<Ex> {
        let mut l = self.term()?;
        loop {
            if self.peek_op('+') || self.peek_op('-') {
                let op = if self.peek_op('+') { '+' } else { '-' };
                self.p += 1;
                let r = self.term()?;
                l = Ex::Bin(op, Box::new(l), Box::new(r));
            } else { return Some(l); }
        }
    }
    fn term(&mut self) -> Option<Ex> {
        let mut l = self.factor()?;
        loop {
            if self.peek_op('*') || self.peek_op('/') {
                let op = if self.peek_op('*') { '*' } else { '/' };
                self.p += 1;
                let r = self.factor()?;
                l = Ex::Bin(op, Box::new(l), Box::new(r));
            } else { return Some(l); }
        }
    }
    fn factor(&mut self) -> Option<Ex> {
        if self.peek_op('-') { self.p += 1; let f = self.factor()?; return Some(Ex::Neg(Box::new(f))); }
        let a = self.atom()?;
        if self.peek_op('^') { self.p += 1; let e = self.factor()?; return Some(Ex::Pow(Box::new(a), Box::new(e))); }
        Some(a)
    }
    fn atom(&mut self) -> Option<Ex> {
        if self.p >= self.t.len() { return None; }
        let tk = self.t[self.p].clone();
        self.p += 1;
        match tk {
            Tok::Num(ip, fp, _) => {
                let mut n = vec![];
                for ch in ip.chars().chain(fp.chars()) { n = mul_small(&n, 10, ch as u32 - '0' as u32); }
                let d = powb(&[10], fp.len() as u64);
                Some(Ex::Num(make(false, n, d)))
            }
            Tok::Name(nm) => {
                if FUNCS.contains(&nm.as_str()) {
                    if !self.peek_op('(') { return None; }
                    self.p += 1;
                    let e = self.expr()?;
                    if !self.peek_op(')') { return None; }
                    self.p += 1;
                    Some(Ex::Fn(nm, Box::new(e)))
                } else { Some(Ex::Var(nm)) }
            }
            Tok::Op('(') => {
                let e = self.expr()?;
                if !self.peek_op(')') { return None; }
                self.p += 1;
                Some(e)
            }
            _ => None,
        }
    }
}

enum EE { Undef(String), DivZero, NonInt, TooLarge }

fn eval(e: &Ex, vars: &HashMap<String, Rat>) -> Result<Rat, EE> {
    match e {
        Ex::Num(r) => Ok(r.clone()),
        Ex::Var(n) => vars.get(n).cloned().ok_or(EE::Undef(n.clone())),
        Ex::Neg(x) => Ok(rneg(eval(x, vars)?)),
        Ex::Bin(op, a, b) => {
            let x = eval(a, vars)?; let y = eval(b, vars)?;
            Ok(match op {
                '+' => radd(&x, &y),
                '-' => radd(&x, &rneg(y)),
                '*' => make(x.neg ^ y.neg, mulb(&x.n, &y.n), mulb(&x.d, &y.d)),
                _ => {
                    if y.n.is_empty() { return Err(EE::DivZero); }
                    make(x.neg ^ y.neg, mulb(&x.n, &y.d), mulb(&x.d, &y.n))
                }
            })
        }
        Ex::Pow(a, b) => {
            let x = eval(a, vars)?; let y = eval(b, vars)?;
            if !is_one(&y.d) { return Err(EE::NonInt); }
            if y.n.len() > 1 || (y.n.len() == 1 && y.n[0] > 1000) { return Err(EE::TooLarge); }
            let ex = if y.n.is_empty() { 0 } else { y.n[0] as u64 };
            if ex == 0 { return Ok(Rat { neg: false, n: vec![1], d: vec![1] }); }
            if y.neg && x.n.is_empty() { return Err(EE::DivZero); }
            if x.n.is_empty() { return Ok(zero()); }
            let pn = powb(&x.n, ex); let pd = powb(&x.d, ex);
            let neg = x.neg && ex % 2 == 1;
            if y.neg { Ok(Rat { neg, n: pd, d: pn }) } else { Ok(Rat { neg, n: pn, d: pd }) }
        }
        Ex::Fn(f, a) => {
            let x = eval(a, vars)?;
            Ok(match f.as_str() {
                "abs" => Rat { neg: false, ..x },
                "num" => from_int(x.neg, x.n),
                "den" => from_int(false, x.d),
                "round" => {
                    let num = addb(&mul_small(&x.n, 2, 0), &x.d);
                    let den = mul_small(&x.d, 2, 0);
                    from_int(x.neg, divmod(&num, &den).0)
                }
                _ => {
                    if is_one(&x.d) { return Ok(x); }
                    let q = divmod(&x.n, &x.d).0;
                    let fl = f == "floor";
                    if x.neg {
                        if fl { from_int(true, addb(&q, &[1])) } else { from_int(true, q) }
                    } else if fl { from_int(false, q) } else { from_int(false, addb(&q, &[1])) }
                }
            })
        }
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut out = String::new();
    let mut vars: HashMap<String, Rat> = HashMap::new();
    for line in input.lines() {
        if line.chars().all(|c| c == ' ' || c == '\t') { continue; }
        let toks = match tokenize(line) { Some(t) => t, None => { out.push_str("ERROR syntax\n"); continue; } };
        // parse statement
        let mut assign: Option<String> = None;
        let mut start = 0;
        if toks.len() >= 2 {
            if let Tok::Name(n) = &toks[0] {
                if !FUNCS.contains(&n.as_str()) && toks[1] == Tok::Op('=') { assign = Some(n.clone()); start = 2; }
            }
        }
        let mut p = P { t: toks, p: start };
        let ex = p.expr();
        let mut places: Option<usize> = None;
        let mut ok = ex.is_some();
        if ok {
            if p.peek_op(':') && assign.is_none() {
                p.p += 1;
                if p.p < p.t.len() {
                    if let Tok::Num(ip, _, false) = &p.t[p.p] {
                        let tr = ip.trim_start_matches('0');
                        if tr.len() <= 3 {
                            let v: usize = if tr.is_empty() { 0 } else { tr.parse().unwrap() };
                            if v <= 100 { places = Some(v); p.p += 1; } else { ok = false; }
                        } else { ok = false; }
                    } else { ok = false; }
                } else { ok = false; }
            }
            if p.p != p.t.len() { ok = false; }
        }
        if !ok { out.push_str("ERROR syntax\n"); continue; }
        let ex = ex.unwrap();
        match eval(&ex, &vars) {
            Err(e) => {
                match e {
                    EE::Undef(n) => { out.push_str("ERROR undefined variable "); out.push_str(&n); out.push('\n'); }
                    EE::DivZero => out.push_str("ERROR division by zero\n"),
                    EE::NonInt => out.push_str("ERROR non-integer exponent\n"),
                    EE::TooLarge => out.push_str("ERROR exponent too large\n"),
                }
            }
            Ok(r) => {
                if let Some(k) = places { out.push_str(&fixed(&r, k)); } else { out.push_str(&fmt(&r)); }
                out.push('\n');
                if let Some(n) = assign { vars.insert(n, r); }
            }
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```