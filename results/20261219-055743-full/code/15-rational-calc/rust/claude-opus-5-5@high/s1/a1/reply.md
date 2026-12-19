The program builds its own arbitrary-precision arithmetic on base-2³² limbs and runs in three stages: tokenize, parse by recursive descent, then evaluate.

- **Limb operations:** addition, subtraction and schoolbook multiplication.
- **Division:** Knuth's Algorithm D.
- **GCD:** Lehmer's algorithm, which uses 32-bit leading-digit approximations so the cost grows with the square of the length, not the cube.
- **Number form:** every result is reduced to lowest terms right after each operation.

```rust
use std::cmp::Ordering;
use std::collections::HashMap;
use std::io::*;

type Nat = Vec<u32>;

fn trim(a: &mut Nat) { while a.last() == Some(&0) { a.pop(); } }

fn cmp_nat(a: &[u32], b: &[u32]) -> Ordering {
    if a.len() != b.len() { return a.len().cmp(&b.len()); }
    for i in (0..a.len()).rev() { if a[i] != b[i] { return a[i].cmp(&b[i]); } }
    Ordering::Equal
}

fn add_nat(a: &[u32], b: &[u32]) -> Nat {
    let (a, b) = if a.len() >= b.len() { (a, b) } else { (b, a) };
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry = 0u64;
    for i in 0..a.len() {
        let s = a[i] as u64 + if i < b.len() { b[i] as u64 } else { 0 } + carry;
        r.push(s as u32);
        carry = s >> 32;
    }
    if carry > 0 { r.push(carry as u32); }
    r
}

fn sub_nat(a: &[u32], b: &[u32]) -> Nat {
    let mut r = Vec::with_capacity(a.len());
    let mut borrow = 0i64;
    for i in 0..a.len() {
        let mut s = a[i] as i64 - borrow - if i < b.len() { b[i] as i64 } else { 0 };
        if s < 0 { s += 1i64 << 32; borrow = 1; } else { borrow = 0; }
        r.push(s as u32);
    }
    trim(&mut r);
    r
}

fn mul_nat(a: &[u32], b: &[u32]) -> Nat {
    if a.is_empty() || b.is_empty() { return vec![]; }
    let mut r = vec![0u32; a.len() + b.len()];
    for i in 0..a.len() {
        let ai = a[i] as u64;
        if ai == 0 { continue; }
        let mut carry = 0u64;
        for j in 0..b.len() {
            let t = ai * b[j] as u64 + r[i + j] as u64 + carry;
            r[i + j] = t as u32;
            carry = t >> 32;
        }
        r[i + b.len()] = carry as u32;
    }
    trim(&mut r);
    r
}

fn mul_small_add(a: &mut Nat, m: u32, add: u32) {
    let mut carry = add as u64;
    for l in a.iter_mut() {
        let t = *l as u64 * m as u64 + carry;
        *l = t as u32;
        carry = t >> 32;
    }
    if carry > 0 { a.push(carry as u32); }
    trim(a);
}

fn divmod_small(a: &[u32], d: u32) -> (Nat, u32) {
    let mut q = vec![0u32; a.len()];
    let mut r = 0u64;
    for i in (0..a.len()).rev() {
        let cur = (r << 32) | a[i] as u64;
        q[i] = (cur / d as u64) as u32;
        r = cur % d as u64;
    }
    trim(&mut q);
    (q, r as u32)
}

fn shl_bits(a: &[u32], s: u32) -> Nat {
    if s == 0 { return a.to_vec(); }
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry = 0u32;
    for &x in a {
        r.push((x << s) | carry);
        carry = x >> (32 - s);
    }
    r.push(carry);
    r
}

fn divmod(a: &[u32], b: &[u32]) -> (Nat, Nat) {
    if cmp_nat(a, b) == Ordering::Less { return (vec![], a.to_vec()); }
    if b.len() == 1 {
        let (q, r) = divmod_small(a, b[0]);
        let mut rr = vec![r];
        trim(&mut rr);
        return (q, rr);
    }
    let s = b.last().unwrap().leading_zeros();
    let mut bn = shl_bits(b, s);
    bn.truncate(b.len());
    let mut an = shl_bits(a, s);
    if an.len() == a.len() { an.push(0); }
    let n = b.len();
    let m = a.len() - n;
    let mut q = vec![0u32; m + 1];
    let base: u64 = 1 << 32;
    for j in (0..=m).rev() {
        let num = ((an[j + n] as u64) << 32) | an[j + n - 1] as u64;
        let mut qhat = num / bn[n - 1] as u64;
        let mut rhat = num % bn[n - 1] as u64;
        while qhat >= base || qhat * bn[n - 2] as u64 > ((rhat << 32) | an[j + n - 2] as u64) {
            qhat -= 1;
            rhat += bn[n - 1] as u64;
            if rhat >= base { break; }
        }
        let mut borrow: i64 = 0;
        let mut carry: u64 = 0;
        for i in 0..n {
            let p = qhat * bn[i] as u64 + carry;
            carry = p >> 32;
            let t = an[i + j] as i64 - borrow - (p & 0xffff_ffff) as i64;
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
                an[i + j] = s2 as u32;
                c = s2 >> 32;
            }
            an[j + n] = an[j + n].wrapping_add(c as u32);
        }
        q[j] = qhat as u32;
    }
    trim(&mut q);
    let mut r: Nat = an[0..n].to_vec();
    if s > 0 {
        for i in 0..n {
            let hi = if i + 1 < n { r[i + 1] } else { 0 };
            r[i] = (r[i] >> s) | (hi << (32 - s));
        }
    }
    trim(&mut r);
    (q, r)
}

fn to_u64(a: &[u32]) -> u64 {
    let lo = *a.first().unwrap_or(&0) as u64;
    let hi = *a.get(1).unwrap_or(&0) as u64;
    lo | (hi << 32)
}
fn from_u64(x: u64) -> Nat {
    let mut v = vec![x as u32, (x >> 32) as u32];
    trim(&mut v);
    v
}
fn gcd_u64(mut a: u64, mut b: u64) -> u64 {
    while b != 0 { let t = a % b; a = b; b = t; }
    a
}
fn mod_u64(a: &[u32], y: u64) -> u64 {
    let mut r: u128 = 0;
    for i in (0..a.len()).rev() { r = ((r << 32) | a[i] as u128) % y as u128; }
    r as u64
}
fn bitlen(a: &[u32]) -> usize {
    if a.is_empty() { 0 } else { a.len() * 32 - a.last().unwrap().leading_zeros() as usize }
}
fn top(a: &[u32], sh: usize) -> i64 {
    let k = sh / 32;
    let off = sh % 32;
    let lo = *a.get(k).unwrap_or(&0) as u64;
    let hi = *a.get(k + 1).unwrap_or(&0) as u64;
    ((((hi << 32) | lo) >> off) & 0xffff_ffff) as i64
}
fn lin(a: &[u32], b: &[u32], x: i64, y: i64) -> Nat {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry: i128 = 0;
    for i in 0..a.len() {
        let bi = *b.get(i).unwrap_or(&0) as i128;
        let t = x as i128 * a[i] as i128 + y as i128 * bi + carry;
        r.push((t & 0xffff_ffff) as u32);
        carry = t >> 32;
    }
    while carry > 0 {
        r.push((carry & 0xffff_ffff) as u32);
        carry >>= 32;
    }
    trim(&mut r);
    r
}

fn gcd(mut a: Nat, mut b: Nat) -> Nat {
    if cmp_nat(&a, &b) == Ordering::Less { std::mem::swap(&mut a, &mut b); }
    loop {
        if b.is_empty() { return a; }
        if a.len() <= 2 { return from_u64(gcd_u64(to_u64(&a), to_u64(&b))); }
        if b.len() <= 2 {
            let y = to_u64(&b);
            let r = mod_u64(&a, y);
            return from_u64(gcd_u64(y, r));
        }
        let n = bitlen(&a);
        let sh = n - 32;
        let mut x = top(&a, sh);
        let mut y = top(&b, sh);
        let (mut aa, mut bb, mut c, mut d) = (1i64, 0i64, 0i64, 1i64);
        loop {
            let yc = y + c;
            let yd = y + d;
            if yc <= 0 || yd <= 0 { break; }
            if x + aa < 0 || x + bb < 0 { break; }
            let q = (x + aa) / yc;
            let q2 = (x + bb) / yd;
            if q != q2 { break; }
            let t = aa - q * c; aa = c; c = t;
            let t = bb - q * d; bb = d; d = t;
            let t = x - q * y; x = y; y = t;
        }
        if bb == 0 {
            let (_, r) = divmod(&a, &b);
            a = b;
            b = r;
        } else {
            let na = lin(&a, &b, aa, bb);
            let nb = lin(&a, &b, c, d);
            a = na;
            b = nb;
        }
    }
}

fn from_dec(s: &str) -> Nat {
    let mut a: Nat = vec![];
    let bytes = s.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        let e = (i + 9).min(bytes.len());
        let mut v = 0u32;
        let mut m = 1u32;
        for k in i..e { v = v * 10 + (bytes[k] - b'0') as u32; m *= 10; }
        mul_small_add(&mut a, m, v);
        i = e;
    }
    a
}

fn to_dec(a: &[u32]) -> String {
    if a.is_empty() { return "0".to_string(); }
    let mut chunks = vec![];
    let mut cur = a.to_vec();
    while !cur.is_empty() {
        let (q, r) = divmod_small(&cur, 1_000_000_000);
        chunks.push(r);
        cur = q;
    }
    let mut s = format!("{}", chunks.last().unwrap());
    for i in (0..chunks.len() - 1).rev() { s.push_str(&format!("{:09}", chunks[i])); }
    s
}

fn pow_nat(base: &[u32], mut e: u32) -> Nat {
    let mut r: Nat = vec![1];
    let mut b = base.to_vec();
    while e > 0 {
        if e & 1 == 1 { r = mul_nat(&r, &b); }
        e >>= 1;
        if e > 0 { b = mul_nat(&b, &b); }
    }
    r
}

#[derive(Clone)]
struct Rat { neg: bool, num: Nat, den: Nat }

fn make(neg: bool, num: Nat, den: Nat) -> Rat {
    if num.is_empty() { return Rat { neg: false, num: vec![], den: vec![1] }; }
    let g = gcd(num.clone(), den.clone());
    if g.len() == 1 && g[0] == 1 { return Rat { neg, num, den }; }
    let n = divmod(&num, &g).0;
    let d = divmod(&den, &g).0;
    Rat { neg, num: n, den: d }
}
fn int_rat(neg: bool, num: Nat) -> Rat {
    let ng = neg && !num.is_empty();
    Rat { neg: ng, num, den: vec![1] }
}
fn neg_rat(a: &Rat) -> Rat {
    let mut r = a.clone();
    if !r.num.is_empty() { r.neg = !r.neg; }
    r
}
fn add_rat(a: &Rat, b: &Rat) -> Rat {
    let n1 = mul_nat(&a.num, &b.den);
    let n2 = mul_nat(&b.num, &a.den);
    let d = mul_nat(&a.den, &b.den);
    let (neg, mag) = if a.neg == b.neg {
        (a.neg, add_nat(&n1, &n2))
    } else {
        match cmp_nat(&n1, &n2) {
            Ordering::Less => (b.neg, sub_nat(&n2, &n1)),
            _ => (a.neg, sub_nat(&n1, &n2)),
        }
    };
    make(neg, mag, d)
}
fn mul_rat(a: &Rat, b: &Rat) -> Rat {
    make(a.neg != b.neg, mul_nat(&a.num, &b.num), mul_nat(&a.den, &b.den))
}
fn div_rat(a: &Rat, b: &Rat) -> Rat {
    make(a.neg != b.neg, mul_nat(&a.num, &b.den), mul_nat(&a.den, &b.num))
}
fn pow_rat(a: &Rat, b: &Rat) -> Result<Rat, String> {
    if !(b.den.len() == 1 && b.den[0] == 1) { return Err("non-integer exponent".into()); }
    if b.num.len() > 1 || (b.num.len() == 1 && b.num[0] > 1000) { return Err("exponent too large".into()); }
    let e = *b.num.first().unwrap_or(&0);
    if e == 0 { return Ok(int_rat(false, vec![1])); }
    if b.neg && a.num.is_empty() { return Err("division by zero".into()); }
    let pn = pow_nat(&a.num, e);
    let pd = pow_nat(&a.den, e);
    let neg = a.neg && (e & 1 == 1);
    if b.neg { Ok(Rat { neg, num: pd, den: pn }) } else { Ok(Rat { neg, num: pn, den: pd }) }
}
fn floor_rat(a: &Rat) -> Rat {
    let (mut q, r) = divmod(&a.num, &a.den);
    if a.neg {
        if !r.is_empty() { q = add_nat(&q, &[1]); }
        int_rat(true, q)
    } else {
        int_rat(false, q)
    }
}
fn round_mag(num: &[u32], den: &[u32]) -> Nat {
    let mut n2 = num.to_vec();
    mul_small_add(&mut n2, 2, 0);
    let n2 = add_nat(&n2, den);
    let mut d2 = den.to_vec();
    mul_small_add(&mut d2, 2, 0);
    divmod(&n2, &d2).0
}
fn fmt_rat(r: &Rat) -> String {
    let mut s = String::new();
    if r.neg { s.push('-'); }
    s.push_str(&to_dec(&r.num));
    if !(r.den.len() == 1 && r.den[0] == 1) {
        s.push('/');
        s.push_str(&to_dec(&r.den));
    }
    s
}
fn fmt_places(r: &Rat, k: usize) -> String {
    let m = mul_nat(&r.num, &pow_nat(&[10], k as u32));
    let q = round_mag(&m, &r.den);
    let mut ds = to_dec(&q);
    while ds.len() < k + 1 { ds.insert(0, '0'); }
    let mut s = String::new();
    if r.neg && !q.is_empty() { s.push('-'); }
    if k > 0 {
        let split = ds.len() - k;
        s.push_str(&ds[..split]);
        s.push('.');
        s.push_str(&ds[split..]);
    } else {
        s.push_str(&ds);
    }
    s
}

enum Tok { Num(String, String, bool), Name(String), Op(u8) }

enum Expr {
    Num(Rat),
    Var(String),
    Neg(Box<Expr>),
    Bin(u8, Box<Expr>, Box<Expr>),
    Func(String, Box<Expr>),
}

fn is_func(s: &str) -> bool { matches!(s, "floor" | "ceil" | "round" | "abs" | "num" | "den") }

fn tokenize(line: &[u8]) -> Option<Vec<Tok>> {
    let mut v = vec![];
    let n = line.len();
    let mut i = 0;
    while i < n {
        let c = line[i];
        if c == b' ' || c == b'\t' { i += 1; continue; }
        if c.is_ascii_digit() {
            let st = i;
            while i < n && line[i].is_ascii_digit() { i += 1; }
            let int = String::from_utf8(line[st..i].to_vec()).unwrap();
            let mut frac = String::new();
            let mut has = false;
            if i + 1 < n && line[i] == b'.' && line[i + 1].is_ascii_digit() {
                i += 1;
                let fs = i;
                while i < n && line[i].is_ascii_digit() { i += 1; }
                frac = String::from_utf8(line[fs..i].to_vec()).unwrap();
                has = true;
            }
            v.push(Tok::Num(int, frac, has));
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < n && (line[i].is_ascii_alphanumeric() || line[i] == b'_') { i += 1; }
            v.push(Tok::Name(String::from_utf8(line[st..i].to_vec()).unwrap()));
        } else if b"+-*/^()=:".contains(&c) {
            v.push(Tok::Op(c));
            i += 1;
        } else {
            return None;
        }
    }
    Some(v)
}

struct P<'a> { t: &'a [Tok], pos: usize }
impl<'a> P<'a> {
    fn peek_op(&self) -> Option<u8> {
        match self.t.get(self.pos) { Some(Tok::Op(c)) => Some(*c), _ => None }
    }
    fn expr(&mut self) -> Option<Expr> {
        let mut l = self.term()?;
        while let Some(c) = self.peek_op() {
            if c == b'+' || c == b'-' {
                self.pos += 1;
                let r = self.term()?;
                l = Expr::Bin(c, Box::new(l), Box::new(r));
            } else { break; }
        }
        Some(l)
    }
    fn term(&mut self) -> Option<Expr> {
        let mut l = self.factor()?;
        while let Some(c) = self.peek_op() {
            if c == b'*' || c == b'/' {
                self.pos += 1;
                let r = self.factor()?;
                l = Expr::Bin(c, Box::new(l), Box::new(r));
            } else { break; }
        }
        Some(l)
    }
    fn factor(&mut self) -> Option<Expr> {
        if self.peek_op() == Some(b'-') {
            self.pos += 1;
            let f = self.factor()?;
            return Some(Expr::Neg(Box::new(f)));
        }
        self.power()
    }
    fn power(&mut self) -> Option<Expr> {
        let a = self.atom()?;
        if self.peek_op() == Some(b'^') {
            self.pos += 1;
            let e = self.factor()?;
            return Some(Expr::Bin(b'^', Box::new(a), Box::new(e)));
        }
        Some(a)
    }
    fn atom(&mut self) -> Option<Expr> {
        match self.t.get(self.pos)? {
            Tok::Num(i, f, _) => {
                self.pos += 1;
                let mut s = i.clone();
                s.push_str(f);
                let num = from_dec(&s);
                let den = pow_nat(&[10], f.len() as u32);
                Some(Expr::Num(make(false, num, den)))
            }
            Tok::Name(nm) => {
                self.pos += 1;
                if is_func(nm) {
                    if self.peek_op() != Some(b'(') { return None; }
                    self.pos += 1;
                    let e = self.expr()?;
                    if self.peek_op() != Some(b')') { return None; }
                    self.pos += 1;
                    Some(Expr::Func(nm.clone(), Box::new(e)))
                } else {
                    Some(Expr::Var(nm.clone()))
                }
            }
            Tok::Op(b'(') => {
                self.pos += 1;
                let e = self.expr()?;
                if self.peek_op() != Some(b')') { return None; }
                self.pos += 1;
                Some(e)
            }
            _ => None,
        }
    }
}

enum Stmt { Assign(String, Expr), Print(Expr), Places(Expr, usize) }

fn parse_stmt(t: &[Tok]) -> Option<Stmt> {
    if t.len() >= 2 {
        if let (Tok::Name(n), Tok::Op(b'=')) = (&t[0], &t[1]) {
            if !is_func(n) {
                let mut p = P { t, pos: 2 };
                let e = p.expr()?;
                if p.pos != t.len() { return None; }
                return Some(Stmt::Assign(n.clone(), e));
            }
        }
    }
    let mut p = P { t, pos: 0 };
    let e = p.expr()?;
    if p.pos == t.len() { return Some(Stmt::Print(e)); }
    if p.peek_op() == Some(b':') && p.pos + 2 == t.len() {
        if let Tok::Num(i, _, false) = &t[p.pos + 1] {
            let s = i.trim_start_matches('0');
            if s.len() > 3 { return None; }
            let v: usize = if s.is_empty() { 0 } else { s.parse().ok()? };
            if v > 100 { return None; }
            return Some(Stmt::Places(e, v));
        }
    }
    None
}

fn eval(e: &Expr, vars: &HashMap<String, Rat>) -> Result<Rat, String> {
    match e {
        Expr::Num(r) => Ok(r.clone()),
        Expr::Var(n) => vars.get(n).cloned().ok_or_else(|| format!("undefined variable {}", n)),
        Expr::Neg(x) => Ok(neg_rat(&eval(x, vars)?)),
        Expr::Bin(op, l, r) => {
            let a = eval(l, vars)?;
            let b = eval(r, vars)?;
            match op {
                b'+' => Ok(add_rat(&a, &b)),
                b'-' => Ok(add_rat(&a, &neg_rat(&b))),
                b'*' => Ok(mul_rat(&a, &b)),
                b'/' => {
                    if b.num.is_empty() { Err("division by zero".into()) } else { Ok(div_rat(&a, &b)) }
                }
                _ => pow_rat(&a, &b),
            }
        }
        Expr::Func(name, x) => {
            let v = eval(x, vars)?;
            Ok(match name.as_str() {
                "floor" => floor_rat(&v),
                "ceil" => neg_rat(&floor_rat(&neg_rat(&v))),
                "round" => {
                    let q = round_mag(&v.num, &v.den);
                    int_rat(v.neg, q)
                }
                "abs" => Rat { neg: false, num: v.num, den: v.den },
                "num" => int_rat(v.neg, v.num),
                _ => int_rat(false, v.den),
            })
        }
    }
}

fn main() {
    let mut input = Vec::new();
    stdin().read_to_end(&mut input).unwrap();
    let mut out = String::new();
    let mut vars: HashMap<String, Rat> = HashMap::new();
    for raw in input.split(|&c| c == b'\n') {
        let mut line = raw;
        if line.last() == Some(&b'\r') { line = &line[..line.len() - 1]; }
        if line.iter().all(|&c| c == b' ' || c == b'\t') { continue; }
        let st = tokenize(line).and_then(|t| parse_stmt(&t));
        let st = match st {
            Some(s) => s,
            None => { out.push_str("ERROR syntax\n"); continue; }
        };
        let res = match &st {
            Stmt::Assign(n, e) => eval(e, &vars).map(|v| {
                let s = fmt_rat(&v);
                vars.insert(n.clone(), v);
                s
            }),
            Stmt::Print(e) => eval(e, &vars).map(|v| fmt_rat(&v)),
            Stmt::Places(e, k) => eval(e, &vars).map(|v| fmt_places(&v, *k)),
        };
        match res {
            Ok(s) => { out.push_str(&s); out.push('\n'); }
            Err(m) => { out.push_str("ERROR "); out.push_str(&m); out.push('\n'); }
        }
    }
    stdout().write_all(out.as_bytes()).unwrap();
}
```