```rust
use std::cmp::Ordering;
use std::collections::HashMap;
use std::io::{self, Read, Write};

type Mag = Vec<u32>;

fn trim(v: &mut Mag) {
    while let Some(&0) = v.last() {
        v.pop();
    }
}

fn is_one(m: &[u32]) -> bool {
    m.len() == 1 && m[0] == 1
}

fn mag_cmp(a: &[u32], b: &[u32]) -> Ordering {
    if a.len() != b.len() {
        return a.len().cmp(&b.len());
    }
    for i in (0..a.len()).rev() {
        if a[i] != b[i] {
            return a[i].cmp(&b[i]);
        }
    }
    Ordering::Equal
}

fn mag_add(a: &[u32], b: &[u32]) -> Mag {
    let n = a.len().max(b.len());
    let mut r = Vec::with_capacity(n + 1);
    let mut carry = 0u64;
    for i in 0..n {
        let x = *a.get(i).unwrap_or(&0) as u64 + *b.get(i).unwrap_or(&0) as u64 + carry;
        r.push(x as u32);
        carry = x >> 32;
    }
    if carry > 0 {
        r.push(carry as u32);
    }
    r
}

// requires a >= b
fn mag_sub(a: &[u32], b: &[u32]) -> Mag {
    let mut r = Vec::with_capacity(a.len());
    let mut borrow = 0i64;
    for i in 0..a.len() {
        let mut d = a[i] as i64 - borrow - *b.get(i).unwrap_or(&0) as i64;
        if d < 0 {
            d += 1i64 << 32;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r.push(d as u32);
    }
    trim(&mut r);
    r
}

fn mag_mul(a: &[u32], b: &[u32]) -> Mag {
    if a.is_empty() || b.is_empty() {
        return Vec::new();
    }
    let mut r = vec![0u32; a.len() + b.len()];
    for i in 0..a.len() {
        let mut carry = 0u64;
        let ai = a[i] as u64;
        for j in 0..b.len() {
            let t = ai * (b[j] as u64) + (r[i + j] as u64) + carry;
            r[i + j] = t as u32;
            carry = t >> 32;
        }
        r[i + b.len()] = carry as u32;
    }
    trim(&mut r);
    r
}

fn mag_mul_small_add(a: &[u32], m: u32, add: u32) -> Mag {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry = add as u64;
    for &x in a {
        let t = x as u64 * m as u64 + carry;
        r.push(t as u32);
        carry = t >> 32;
    }
    if carry > 0 {
        r.push(carry as u32);
    }
    trim(&mut r);
    r
}

fn divmod_small(a: &[u32], d: u32) -> (Mag, u32) {
    let mut q = vec![0u32; a.len()];
    let mut rem = 0u64;
    for i in (0..a.len()).rev() {
        let cur = (rem << 32) | a[i] as u64;
        q[i] = (cur / d as u64) as u32;
        rem = cur % d as u64;
    }
    trim(&mut q);
    (q, rem as u32)
}

fn shl_bits(src: &[u32], s: u32) -> Mag {
    let mut out = vec![0u32; src.len() + 1];
    if s == 0 {
        out[..src.len()].copy_from_slice(src);
    } else {
        let mut carry = 0u32;
        for i in 0..src.len() {
            out[i] = (src[i] << s) | carry;
            carry = src[i] >> (32 - s);
        }
        out[src.len()] = carry;
    }
    out
}

fn mag_divmod(u: &[u32], v: &[u32]) -> (Mag, Mag) {
    if mag_cmp(u, v) == Ordering::Less {
        return (Vec::new(), u.to_vec());
    }
    if v.len() == 1 {
        let (q, r) = divmod_small(u, v[0]);
        let mut rv = vec![r];
        trim(&mut rv);
        return (q, rv);
    }
    let n = v.len();
    let m = u.len() - n;
    let s = v[n - 1].leading_zeros();
    let vfull = shl_bits(v, s);
    let vn = &vfull[..n];
    let mut un = shl_bits(u, s);
    let mut q = vec![0u32; m + 1];
    let base: u128 = 1u128 << 32;
    let vtop = vn[n - 1] as u128;
    let vnext = vn[n - 2] as u128;
    for j in (0..=m).rev() {
        let num = ((un[j + n] as u128) << 32) | (un[j + n - 1] as u128);
        let mut qhat = num / vtop;
        let mut rhat = num % vtop;
        loop {
            if qhat >= base || qhat * vnext > ((rhat << 32) | (un[j + n - 2] as u128)) {
                qhat -= 1;
                rhat += vtop;
                if rhat < base {
                    continue;
                }
            }
            break;
        }
        let qh = qhat as u64;
        let mut k: i64 = 0;
        for i in 0..n {
            let p = qh * (vn[i] as u64);
            let t = un[i + j] as i64 - k - (p & 0xFFFF_FFFF) as i64;
            un[i + j] = t as u32;
            k = (p >> 32) as i64 - (t >> 32);
        }
        let t = un[j + n] as i64 - k;
        un[j + n] = t as u32;
        if t < 0 {
            qhat -= 1;
            let mut c = 0u64;
            for i in 0..n {
                let s2 = un[i + j] as u64 + vn[i] as u64 + c;
                un[i + j] = s2 as u32;
                c = s2 >> 32;
            }
            un[j + n] = un[j + n].wrapping_add(c as u32);
        }
        q[j] = qhat as u32;
    }
    let mut r = vec![0u32; n];
    for i in 0..n {
        r[i] = if s == 0 {
            un[i]
        } else {
            (un[i] >> s) | (un[i + 1] << (32 - s))
        };
    }
    trim(&mut q);
    trim(&mut r);
    (q, r)
}

fn mag_bitlen(a: &[u32]) -> usize {
    match a.last() {
        None => 0,
        Some(&top) => 32 * (a.len() - 1) + (32 - top.leading_zeros() as usize),
    }
}

fn shr_u128(a: &[u32], sh: usize) -> u128 {
    let w = sh / 32;
    let r = (sh % 32) as u32;
    let mut v: u128 = 0;
    for k in 0..4 {
        if w + k < a.len() {
            v |= (a[w + k] as u128) << (32 * k);
        }
    }
    v >> r
}

fn from_u128(x: u128) -> Mag {
    let mut v = vec![x as u32, (x >> 32) as u32, (x >> 64) as u32, (x >> 96) as u32];
    trim(&mut v);
    v
}

fn mag_small(a: &[u32]) -> u64 {
    if a.len() > 2 {
        return u64::MAX;
    }
    let mut v = 0u64;
    for (i, &x) in a.iter().enumerate() {
        v |= (x as u64) << (32 * i);
    }
    v
}

fn floordiv_i128(n: i128, d: i128) -> i128 {
    let q = n / d;
    let r = n % d;
    if r != 0 && ((r < 0) != (d < 0)) {
        q - 1
    } else {
        q
    }
}

// returns ka*a + kb*b (assumed nonnegative)
fn lincomb(a: &[u32], ka: i128, b: &[u32], kb: i128) -> Mag {
    let ta = mag_mul(a, &from_u128(ka.unsigned_abs()));
    let tb = mag_mul(b, &from_u128(kb.unsigned_abs()));
    if (ka >= 0) == (kb >= 0) {
        mag_add(&ta, &tb)
    } else if mag_cmp(&ta, &tb) == Ordering::Less {
        mag_sub(&tb, &ta)
    } else {
        mag_sub(&ta, &tb)
    }
}

// Lehmer's gcd (Knuth Algorithm L)
fn mag_gcd(a0: &[u32], b0: &[u32]) -> Mag {
    let (mut a, mut b) = if mag_cmp(a0, b0) == Ordering::Less {
        (b0.to_vec(), a0.to_vec())
    } else {
        (a0.to_vec(), b0.to_vec())
    };
    loop {
        if b.is_empty() {
            return a;
        }
        if a.len() <= 2 {
            let mut x = mag_small(&a);
            let mut y = mag_small(&b);
            while y != 0 {
                let t = x % y;
                x = y;
                y = t;
            }
            return from_u128(x as u128);
        }
        let bl = mag_bitlen(&a);
        let sh = if bl > 62 { bl - 62 } else { 0 };
        let mut x = shr_u128(&a, sh) as i128;
        let mut y = shr_u128(&b, sh) as i128;
        let (mut ca, mut cb, mut cc, mut cd) = (1i128, 0i128, 0i128, 1i128);
        loop {
            if y + cc == 0 || y + cd == 0 {
                break;
            }
            let q1 = floordiv_i128(x + ca, y + cc);
            let q2 = floordiv_i128(x + cb, y + cd);
            if q1 != q2 {
                break;
            }
            let q = q1;
            let t = ca - q * cc;
            ca = cc;
            cc = t;
            let t = cb - q * cd;
            cb = cd;
            cd = t;
            let t = x - q * y;
            x = y;
            y = t;
        }
        if cb == 0 {
            let (_, r) = mag_divmod(&a, &b);
            a = b;
            b = r;
        } else {
            let na = lincomb(&a, ca, &b, cb);
            let nb = lincomb(&a, cc, &b, cd);
            a = na;
            b = nb;
        }
    }
}

fn mag_pow(b: &[u32], e: u32) -> Mag {
    let mut result: Mag = vec![1];
    let mut base: Mag = b.to_vec();
    let mut e = e;
    while e > 0 {
        if e & 1 == 1 {
            result = mag_mul(&result, &base);
        }
        e >>= 1;
        if e > 0 {
            base = mag_mul(&base, &base);
        }
    }
    result
}

fn mag_to_dec(a: &[u32]) -> String {
    if a.is_empty() {
        return "0".to_string();
    }
    let mut chunks: Vec<u32> = Vec::new();
    let mut cur = a.to_vec();
    while !cur.is_empty() {
        let (q, r) = divmod_small(&cur, 1_000_000_000);
        chunks.push(r);
        cur = q;
    }
    let mut s = String::new();
    s += &format!("{}", chunks[chunks.len() - 1]);
    for c in chunks.iter().rev().skip(1) {
        s += &format!("{:09}", c);
    }
    s
}

#[derive(Clone)]
struct Rat {
    neg: bool,
    num: Mag,
    den: Mag,
}

fn rat_int(neg: bool, mag: Mag) -> Rat {
    let neg = neg && !mag.is_empty();
    Rat { neg, num: mag, den: vec![1] }
}

fn rat_new(neg: bool, num: Mag, den: Mag) -> Rat {
    if num.is_empty() {
        return rat_int(false, Vec::new());
    }
    if is_one(&den) {
        return Rat { neg, num, den };
    }
    let g = mag_gcd(&num, &den);
    if is_one(&g) {
        return Rat { neg, num, den };
    }
    let (n2, _) = mag_divmod(&num, &g);
    let (d2, _) = mag_divmod(&den, &g);
    Rat { neg, num: n2, den: d2 }
}

fn signed_add(na: bool, ma: Mag, nb: bool, mb: Mag) -> (bool, Mag) {
    if na == nb {
        let m = mag_add(&ma, &mb);
        (na && !m.is_empty(), m)
    } else if mag_cmp(&ma, &mb) == Ordering::Less {
        let m = mag_sub(&mb, &ma);
        (nb && !m.is_empty(), m)
    } else {
        let m = mag_sub(&ma, &mb);
        (na && !m.is_empty(), m)
    }
}

fn rat_add(a: &Rat, b: &Rat) -> Rat {
    let t1 = mag_mul(&a.num, &b.den);
    let t2 = mag_mul(&b.num, &a.den);
    let (neg, num) = signed_add(a.neg, t1, b.neg, t2);
    let den = mag_mul(&a.den, &b.den);
    rat_new(neg, num, den)
}

fn rat_neg(a: &Rat) -> Rat {
    Rat {
        neg: !a.neg && !a.num.is_empty(),
        num: a.num.clone(),
        den: a.den.clone(),
    }
}

fn rat_sub(a: &Rat, b: &Rat) -> Rat {
    rat_add(a, &rat_neg(b))
}

fn rat_mul(a: &Rat, b: &Rat) -> Rat {
    if a.num.is_empty() || b.num.is_empty() {
        return rat_int(false, Vec::new());
    }
    let g1 = mag_gcd(&a.num, &b.den);
    let g2 = mag_gcd(&b.num, &a.den);
    let an = mag_divmod(&a.num, &g1).0;
    let bd = mag_divmod(&b.den, &g1).0;
    let bn = mag_divmod(&b.num, &g2).0;
    let ad = mag_divmod(&a.den, &g2).0;
    Rat {
        neg: a.neg != b.neg,
        num: mag_mul(&an, &bn),
        den: mag_mul(&bd, &ad),
    }
}

// b must be nonzero
fn rat_div(a: &Rat, b: &Rat) -> Rat {
    let inv = Rat {
        neg: b.neg,
        num: b.den.clone(),
        den: b.num.clone(),
    };
    rat_mul(a, &inv)
}

fn rat_floor(a: &Rat) -> Rat {
    let (d, r) = mag_divmod(&a.num, &a.den);
    if !a.neg {
        rat_int(false, d)
    } else if r.is_empty() {
        rat_int(true, d)
    } else {
        rat_int(true, mag_add(&d, &[1]))
    }
}

fn rat_ceil(a: &Rat) -> Rat {
    let (d, r) = mag_divmod(&a.num, &a.den);
    if a.neg {
        rat_int(true, d)
    } else if r.is_empty() {
        rat_int(false, d)
    } else {
        rat_int(false, mag_add(&d, &[1]))
    }
}

fn rat_round(a: &Rat) -> Rat {
    let t = mag_add(&mag_add(&a.num, &a.num), &a.den);
    let den2 = mag_add(&a.den, &a.den);
    let (d, _) = mag_divmod(&t, &den2);
    rat_int(a.neg, d)
}

// a nonzero when negexp is true
fn rat_pow(a: &Rat, k: u32, negexp: bool) -> Rat {
    let pn = mag_pow(&a.num, k);
    let qn = mag_pow(&a.den, k);
    let negres = a.neg && k % 2 == 1;
    if !negexp {
        let neg = negres && !pn.is_empty();
        Rat { neg, num: pn, den: qn }
    } else {
        Rat { neg: negres, num: qn, den: pn }
    }
}

fn rat_str(r: &Rat) -> String {
    let mut s = String::new();
    if r.neg {
        s.push('-');
    }
    s += &mag_to_dec(&r.num);
    if !is_one(&r.den) {
        s.push('/');
        s += &mag_to_dec(&r.den);
    }
    s
}

fn fmt_places(r: &Rat, k: u32) -> String {
    let p10 = mag_pow(&[10], k);
    let t = mag_mul(&r.num, &p10);
    let t2 = mag_add(&t, &t);
    let w = mag_add(&t2, &r.den);
    let d2 = mag_add(&r.den, &r.den);
    let (n, _) = mag_divmod(&w, &d2);
    let mut s = String::new();
    if r.neg && !n.is_empty() {
        s.push('-');
    }
    let (ip, fp) = mag_divmod(&n, &p10);
    s += &mag_to_dec(&ip);
    if k > 0 {
        let f = mag_to_dec(&fp);
        s.push('.');
        for _ in f.len()..(k as usize) {
            s.push('0');
        }
        s += &f;
    }
    s
}

#[derive(Clone)]
enum Tok {
    Num(String),
    Name(String),
    Op(u8),
}

enum Expr {
    Const(Rat),
    Var(String),
    Neg(Box<Expr>),
    Bin(u8, Box<Expr>, Box<Expr>),
    Pow(Box<Expr>, Box<Expr>),
    Func(String, Box<Expr>),
}

enum Stmt {
    Assign(String, Expr),
    Print(Expr),
    Places(Expr, u32),
}

fn is_func(n: &str) -> bool {
    matches!(n, "floor" | "ceil" | "round" | "abs" | "num" | "den")
}

fn tokenize(line: &[u8]) -> Option<Vec<Tok>> {
    let mut out = Vec::new();
    let n = line.len();
    let mut i = 0;
    while i < n {
        let c = line[i];
        if c == b' ' || c == b'\t' {
            i += 1;
        } else if c.is_ascii_digit() {
            let st = i;
            while i < n && line[i].is_ascii_digit() {
                i += 1;
            }
            if i + 1 < n && line[i] == b'.' && line[i + 1].is_ascii_digit() {
                i += 1;
                while i < n && line[i].is_ascii_digit() {
                    i += 1;
                }
            }
            out.push(Tok::Num(String::from_utf8_lossy(&line[st..i]).into_owned()));
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < n && (line[i].is_ascii_alphanumeric() || line[i] == b'_') {
                i += 1;
            }
            out.push(Tok::Name(String::from_utf8_lossy(&line[st..i]).into_owned()));
        } else if b"+-*/^()=:".contains(&c) {
            out.push(Tok::Op(c));
            i += 1;
        } else {
            return None;
        }
    }
    Some(out)
}

fn parse_num(s: &str) -> Rat {
    let (ip, fp) = match s.find('.') {
        Some(i) => (&s[..i], &s[i + 1..]),
        None => (s, ""),
    };
    let mut digits = String::new();
    digits += ip;
    digits += fp;
    let mut val: Mag = Vec::new();
    for c in digits.bytes() {
        val = mag_mul_small_add(&val, 10, (c - b'0') as u32);
    }
    if fp.is_empty() {
        return rat_int(false, val);
    }
    let mut den: Mag = vec![1];
    for _ in 0..fp.len() {
        den = mag_mul_small_add(&den, 10, 0);
    }
    rat_new(false, val, den)
}

fn parse_places(s: &str) -> Option<u32> {
    let mut v: u32 = 0;
    for c in s.bytes() {
        v = v * 10 + (c - b'0') as u32;
        if v > 100 {
            return None;
        }
    }
    Some(v)
}

struct Parser {
    t: Vec<Tok>,
    p: usize,
}

impl Parser {
    fn is_op(&self, c: u8) -> bool {
        matches!(self.t.get(self.p), Some(Tok::Op(x)) if *x == c)
    }

    fn expect(&mut self, c: u8) -> Option<()> {
        if self.is_op(c) {
            self.p += 1;
            Some(())
        } else {
            None
        }
    }

    fn expr(&mut self) -> Option<Expr> {
        let mut l = self.term()?;
        loop {
            let op = if self.is_op(b'+') {
                b'+'
            } else if self.is_op(b'-') {
                b'-'
            } else {
                break;
            };
            self.p += 1;
            let r = self.term()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r));
        }
        Some(l)
    }

    fn term(&mut self) -> Option<Expr> {
        let mut l = self.factor()?;
        loop {
            let op = if self.is_op(b'*') {
                b'*'
            } else if self.is_op(b'/') {
                b'/'
            } else {
                break;
            };
            self.p += 1;
            let r = self.factor()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r));
        }
        Some(l)
    }

    fn factor(&mut self) -> Option<Expr> {
        if self.is_op(b'-') {
            self.p += 1;
            let f = self.factor()?;
            Some(Expr::Neg(Box::new(f)))
        } else {
            self.power()
        }
    }

    fn power(&mut self) -> Option<Expr> {
        let a = self.atom()?;
        if self.is_op(b'^') {
            self.p += 1;
            let e = self.factor()?;
            Some(Expr::Pow(Box::new(a), Box::new(e)))
        } else {
            Some(a)
        }
    }

    fn atom(&mut self) -> Option<Expr> {
        let tok = self.t.get(self.p)?.clone();
        match tok {
            Tok::Num(s) => {
                self.p += 1;
                Some(Expr::Const(parse_num(&s)))
            }
            Tok::Name(n) => {
                self.p += 1;
                if is_func(&n) {
                    self.expect(b'(')?;
                    let e = self.expr()?;
                    self.expect(b')')?;
                    Some(Expr::Func(n, Box::new(e)))
                } else {
                    Some(Expr::Var(n))
                }
            }
            Tok::Op(b'(') => {
                self.p += 1;
                let e = self.expr()?;
                self.expect(b')')?;
                Some(e)
            }
            _ => None,
        }
    }
}

fn parse_stmt(toks: Vec<Tok>) -> Option<Stmt> {
    let assign_name = match (toks.get(0), toks.get(1)) {
        (Some(Tok::Name(n)), Some(Tok::Op(b'='))) if !is_func(n) => Some(n.clone()),
        _ => None,
    };
    let len = toks.len();
    let mut ps = Parser { t: toks, p: 0 };
    if let Some(name) = assign_name {
        ps.p = 2;
        let e = ps.expr()?;
        if ps.p != len {
            return None;
        }
        return Some(Stmt::Assign(name, e));
    }
    let e = ps.expr()?;
    if ps.is_op(b':') {
        ps.p += 1;
        let k = match ps.t.get(ps.p) {
            Some(Tok::Num(s)) if !s.contains('.') => parse_places(s)?,
            _ => return None,
        };
        ps.p += 1;
        if ps.p != len {
            return None;
        }
        return Some(Stmt::Places(e, k));
    }
    if ps.p != len {
        return None;
    }
    Some(Stmt::Print(e))
}

fn rat_pow_checked(a: &Rat, e: &Rat) -> Result<Rat, String> {
    if !is_one(&e.den) {
        return Err("non-integer exponent".to_string());
    }
    let v = mag_small(&e.num);
    if v > 1000 {
        return Err("exponent too large".to_string());
    }
    if a.num.is_empty() && e.neg && v != 0 {
        return Err("division by zero".to_string());
    }
    Ok(rat_pow(a, v as u32, e.neg))
}

fn eval(e: &Expr, vars: &HashMap<String, Rat>) -> Result<Rat, String> {
    match e {
        Expr::Const(r) => Ok(r.clone()),
        Expr::Var(n) => match vars.get(n) {
            Some(v) => Ok(v.clone()),
            None => Err(format!("undefined variable {}", n)),
        },
        Expr::Neg(x) => {
            let v = eval(x, vars)?;
            Ok(rat_neg(&v))
        }
        Expr::Bin(op, l, r) => {
            let a = eval(l, vars)?;
            let b = eval(r, vars)?;
            match *op {
                b'+' => Ok(rat_add(&a, &b)),
                b'-' => Ok(rat_sub(&a, &b)),
                b'*' => Ok(rat_mul(&a, &b)),
                _ => {
                    if b.num.is_empty() {
                        Err("division by zero".to_string())
                    } else {
                        Ok(rat_div(&a, &b))
                    }
                }
            }
        }
        Expr::Pow(l, r) => {
            let a = eval(l, vars)?;
            let b = eval(r, vars)?;
            rat_pow_checked(&a, &b)
        }
        Expr::Func(name, x) => {
            let v = eval(x, vars)?;
            Ok(match name.as_str() {
                "floor" => rat_floor(&v),
                "ceil" => rat_ceil(&v),
                "round" => rat_round(&v),
                "abs" => Rat {
                    neg: false,
                    num: v.num,
                    den: v.den,
                },
                "num" => rat_int(v.neg, v.num),
                _ => rat_int(false, v.den),
            })
        }
    }
}

fn parse_line_value(s: &str) -> Mag {
    mag_mul_small_add(&[], 0, s.len() as u32)
}

fn main() {
    let _ = parse_line_value;
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).expect("read");
    let mut vars: HashMap<String, Rat> = HashMap::new();
    let mut out = String::new();
    for line in input.lines() {
        let toks = match tokenize(line.as_bytes()) {
            Some(t) => t,
            None => {
                out.push_str("ERROR syntax\n");
                continue;
            }
        };
        if toks.is_empty() {
            continue;
        }
        let stmt = match parse_stmt(toks) {
            Some(s) => s,
            None => {
                out.push_str("ERROR syntax\n");
                continue;
            }
        };
        match stmt {
            Stmt::Assign(name, e) => match eval(&e, &vars) {
                Ok(v) => {
                    out.push_str(&rat_str(&v));
                    out.push('\n');
                    vars.insert(name, v);
                }
                Err(m) => {
                    out.push_str("ERROR ");
                    out.push_str(&m);
                    out.push('\n');
                }
            },
            Stmt::Print(e) => match eval(&e, &vars) {
                Ok(v) => {
                    out.push_str(&rat_str(&v));
                    out.push('\n');
                }
                Err(m) => {
                    out.push_str("ERROR ");
                    out.push_str(&m);
                    out.push('\n');
                }
            },
            Stmt::Places(e, k) => match eval(&e, &vars) {
                Ok(v) => {
                    out.push_str(&fmt_places(&v, k));
                    out.push('\n');
                }
                Err(m) => {
                    out.push_str("ERROR ");
                    out.push_str(&m);
                    out.push('\n');
                }
            },
        }
    }
    io::stdout().write_all(out.as_bytes()).expect("write");
}
```