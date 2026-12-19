```rust
use std::cmp::Ordering;
use std::collections::HashMap;
use std::io::{self, Read, Write};

type Nat = Vec<u32>;

fn norm(mut v: Nat) -> Nat {
    while let Some(&0) = v.last() {
        v.pop();
    }
    v
}

fn nat_from_u32(x: u32) -> Nat {
    norm(vec![x])
}

fn cmp_nat(a: &[u32], b: &[u32]) -> Ordering {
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

fn add_nat(a: &[u32], b: &[u32]) -> Nat {
    let (l, s) = if a.len() >= b.len() { (a, b) } else { (b, a) };
    let mut r = Vec::with_capacity(l.len() + 1);
    let mut carry = 0u64;
    for i in 0..l.len() {
        let x = l[i] as u64 + if i < s.len() { s[i] as u64 } else { 0 } + carry;
        r.push(x as u32);
        carry = x >> 32;
    }
    r.push(carry as u32);
    norm(r)
}

// requires a >= b
fn sub_nat(a: &[u32], b: &[u32]) -> Nat {
    let mut r = Vec::with_capacity(a.len());
    let mut borrow = 0i64;
    for i in 0..a.len() {
        let mut t = a[i] as i64 - borrow - if i < b.len() { b[i] as i64 } else { 0 };
        if t < 0 {
            t += 1i64 << 32;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r.push(t as u32);
    }
    norm(r)
}

fn mul_nat(a: &[u32], b: &[u32]) -> Nat {
    if a.is_empty() || b.is_empty() {
        return vec![];
    }
    let mut r = vec![0u32; a.len() + b.len()];
    for i in 0..a.len() {
        let mut carry = 0u64;
        let ai = a[i] as u64;
        for j in 0..b.len() {
            let cur = r[i + j] as u64 + ai * (b[j] as u64) + carry;
            r[i + j] = cur as u32;
            carry = cur >> 32;
        }
        r[i + b.len()] = carry as u32;
    }
    norm(r)
}

fn mul_small(a: &[u32], m: u32) -> Nat {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry = 0u64;
    for &x in a {
        let cur = x as u64 * m as u64 + carry;
        r.push(cur as u32);
        carry = cur >> 32;
    }
    r.push(carry as u32);
    norm(r)
}

fn divmod_small(a: &[u32], d: u32) -> (Nat, u32) {
    let mut q = vec![0u32; a.len()];
    let mut rem = 0u64;
    for i in (0..a.len()).rev() {
        let cur = (rem << 32) | a[i] as u64;
        q[i] = (cur / d as u64) as u32;
        rem = cur % d as u64;
    }
    (norm(q), rem as u32)
}

fn shl_vec(a: &[u32], s: u32) -> Nat {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry = 0u32;
    for &x in a {
        let v = if s == 0 { x } else { (x << s) | carry };
        carry = if s == 0 { 0 } else { x >> (32 - s) };
        r.push(v);
    }
    r.push(carry);
    r
}

// returns (quotient, remainder); v must be nonzero
fn divmod(u: &[u32], v: &[u32]) -> (Nat, Nat) {
    if cmp_nat(u, v) == Ordering::Less {
        return (vec![], u.to_vec());
    }
    if v.len() == 1 {
        let (q, r) = divmod_small(u, v[0]);
        return (q, nat_from_u32(r));
    }
    let n = v.len();
    let m = u.len() - n;
    let s = v[n - 1].leading_zeros();
    let mut vn = shl_vec(v, s);
    vn.truncate(n);
    let mut un = shl_vec(u, s);
    let mut q = vec![0u32; m + 1];
    const B: u64 = 1u64 << 32;
    let vtop = vn[n - 1] as u64;
    let vnext = vn[n - 2] as u64;
    for j in (0..=m).rev() {
        let num = ((un[j + n] as u64) << 32) | (un[j + n - 1] as u64);
        let mut qhat = num / vtop;
        let mut rhat = num % vtop;
        while qhat >= B || qhat * vnext > ((rhat << 32) | (un[j + n - 2] as u64)) {
            qhat -= 1;
            rhat += vtop;
            if rhat >= B {
                break;
            }
        }
        // multiply and subtract
        let mut borrow: i64 = 0;
        let mut carry: u64 = 0;
        for i in 0..n {
            let p = qhat * (vn[i] as u64) + carry;
            carry = p >> 32;
            let t = un[i + j] as i64 - (p & 0xffff_ffff) as i64 - borrow;
            un[i + j] = t as u32;
            borrow = if t < 0 { 1 } else { 0 };
        }
        let t = un[j + n] as i64 - carry as i64 - borrow;
        un[j + n] = t as u32;
        if t < 0 {
            qhat -= 1;
            let mut c: u64 = 0;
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
    (norm(q), norm(r))
}

fn gcd(a: &[u32], b: &[u32]) -> Nat {
    let mut x = a.to_vec();
    let mut y = b.to_vec();
    while !y.is_empty() {
        let (_, r) = divmod(&x, &y);
        x = y;
        y = r;
    }
    x
}

fn to_dec(a: &[u32]) -> String {
    if a.is_empty() {
        return "0".to_string();
    }
    let mut chunks = Vec::new();
    let mut x = a.to_vec();
    while !x.is_empty() {
        let (q, r) = divmod_small(&x, 1_000_000_000);
        chunks.push(r);
        x = q;
    }
    let mut s = String::new();
    s += &format!("{}", chunks.last().unwrap());
    for c in chunks.iter().rev().skip(1) {
        s += &format!("{:09}", c);
    }
    s
}

fn nat_pow(base: &[u32], mut e: u64) -> Nat {
    let mut result: Nat = vec![1];
    let mut b = base.to_vec();
    while e > 0 {
        if e & 1 == 1 {
            result = mul_nat(&result, &b);
        }
        e >>= 1;
        if e > 0 {
            b = mul_nat(&b, &b);
        }
    }
    result
}

fn is_one(a: &[u32]) -> bool {
    a.len() == 1 && a[0] == 1
}

#[derive(Clone)]
struct Rat {
    neg: bool,
    n: Nat,
    d: Nat,
}

fn make(neg: bool, n: Nat, d: Nat) -> Rat {
    if n.is_empty() {
        return Rat { neg: false, n, d: vec![1] };
    }
    if is_one(&d) {
        return Rat { neg, n, d };
    }
    let g = gcd(&n, &d);
    if is_one(&g) {
        return Rat { neg, n, d };
    }
    let n2 = divmod(&n, &g).0;
    let d2 = divmod(&d, &g).0;
    Rat { neg, n: n2, d: d2 }
}

fn make_int(neg: bool, m: Nat) -> Rat {
    Rat { neg: neg && !m.is_empty(), n: m, d: vec![1] }
}

fn r_add(a: &Rat, b: &Rat) -> Rat {
    let t1 = mul_nat(&a.n, &b.d);
    let t2 = mul_nat(&b.n, &a.d);
    let d = mul_nat(&a.d, &b.d);
    let (neg, n) = if a.neg == b.neg {
        (a.neg, add_nat(&t1, &t2))
    } else {
        match cmp_nat(&t1, &t2) {
            Ordering::Less => (b.neg, sub_nat(&t2, &t1)),
            _ => (a.neg, sub_nat(&t1, &t2)),
        }
    };
    make(neg, n, d)
}

fn r_neg(a: &Rat) -> Rat {
    Rat { neg: !a.neg && !a.n.is_empty(), n: a.n.clone(), d: a.d.clone() }
}

fn r_mul(a: &Rat, b: &Rat) -> Rat {
    make(a.neg != b.neg, mul_nat(&a.n, &b.n), mul_nat(&a.d, &b.d))
}

// b must be nonzero
fn r_div(a: &Rat, b: &Rat) -> Rat {
    make(a.neg != b.neg, mul_nat(&a.n, &b.d), mul_nat(&a.d, &b.n))
}

fn pow_rat(a: &Rat, m: u64, neg_e: bool) -> Rat {
    let mut num = nat_pow(&a.n, m);
    let mut den = nat_pow(&a.d, m);
    let neg = a.neg && m % 2 == 1;
    if neg_e {
        std::mem::swap(&mut num, &mut den);
    }
    let neg = neg && !num.is_empty();
    Rat { neg, n: num, d: den }
}

fn lit(digits: &[u8], frac: usize) -> Rat {
    let mut n: Nat = Vec::new();
    for &c in digits {
        n = add_nat(&mul_small(&n, 10), &[(c - b'0') as u32]);
    }
    let d = nat_pow(&[10], frac as u64);
    make(false, n, d)
}

#[derive(Clone, Copy)]
enum Func {
    Floor,
    Ceil,
    Round,
    Abs,
    Num,
    Den,
}

fn func_of(name: &str) -> Option<Func> {
    match name {
        "floor" => Some(Func::Floor),
        "ceil" => Some(Func::Ceil),
        "round" => Some(Func::Round),
        "abs" => Some(Func::Abs),
        "num" => Some(Func::Num),
        "den" => Some(Func::Den),
        _ => None,
    }
}

fn apply_func(f: Func, a: &Rat) -> Rat {
    match f {
        Func::Abs => Rat { neg: false, n: a.n.clone(), d: a.d.clone() },
        Func::Num => Rat { neg: a.neg, n: a.n.clone(), d: vec![1] },
        Func::Den => Rat { neg: false, n: a.d.clone(), d: vec![1] },
        _ => {
            let (q, r) = divmod(&a.n, &a.d);
            let rz = r.is_empty();
            match f {
                Func::Floor => {
                    if !a.neg {
                        make_int(false, q)
                    } else if rz {
                        make_int(true, q)
                    } else {
                        make_int(true, add_nat(&q, &[1]))
                    }
                }
                Func::Ceil => {
                    if !a.neg {
                        make_int(false, if rz { q } else { add_nat(&q, &[1]) })
                    } else {
                        make_int(true, q)
                    }
                }
                _ => {
                    let twice = add_nat(&r, &r);
                    let up = cmp_nat(&twice, &a.d) != Ordering::Less;
                    let m = if up { add_nat(&q, &[1]) } else { q };
                    make_int(a.neg, m)
                }
            }
        }
    }
}

enum Expr {
    Lit(Rat),
    Var(String),
    Neg(Box<Expr>),
    Bin(u8, Box<Expr>, Box<Expr>),
    Pow(Box<Expr>, Box<Expr>),
    Func(Func, Box<Expr>),
}

fn eval(e: &Expr, env: &HashMap<String, Rat>) -> Result<Rat, String> {
    match e {
        Expr::Lit(r) => Ok(r.clone()),
        Expr::Var(name) => env
            .get(name)
            .cloned()
            .ok_or_else(|| format!("undefined variable {}", name)),
        Expr::Neg(x) => {
            let v = eval(x, env)?;
            Ok(r_neg(&v))
        }
        Expr::Bin(op, l, r) => {
            let a = eval(l, env)?;
            let b = eval(r, env)?;
            match *op {
                b'+' => Ok(r_add(&a, &b)),
                b'-' => Ok(r_add(&a, &r_neg(&b))),
                b'*' => Ok(r_mul(&a, &b)),
                _ => {
                    if b.n.is_empty() {
                        Err("division by zero".to_string())
                    } else {
                        Ok(r_div(&a, &b))
                    }
                }
            }
        }
        Expr::Pow(l, r) => {
            let a = eval(l, env)?;
            let b = eval(r, env)?;
            if !is_one(&b.d) {
                return Err("non-integer exponent".to_string());
            }
            if b.n.len() > 1 || (b.n.len() == 1 && b.n[0] > 1000) {
                return Err("exponent too large".to_string());
            }
            let m: u64 = if b.n.is_empty() { 0 } else { b.n[0] as u64 };
            let neg_e = b.neg && m > 0;
            if neg_e && a.n.is_empty() {
                return Err("division by zero".to_string());
            }
            Ok(pow_rat(&a, m, neg_e))
        }
        Expr::Func(f, x) => {
            let v = eval(x, env)?;
            Ok(apply_func(*f, &v))
        }
    }
}

#[derive(Clone)]
enum Tok {
    Num { digits: Vec<u8>, frac: usize, dot: bool },
    Name(String),
    Op(u8),
}

fn tokenize(s: &[u8]) -> Option<Vec<Tok>> {
    let mut toks = Vec::new();
    let mut i = 0;
    while i < s.len() {
        let c = s[i];
        if c == b' ' || c == b'\t' {
            i += 1;
        } else if c.is_ascii_digit() {
            let st = i;
            while i < s.len() && s[i].is_ascii_digit() {
                i += 1;
            }
            let mut digits = s[st..i].to_vec();
            let mut frac = 0usize;
            let mut dot = false;
            if i + 1 < s.len() && s[i] == b'.' && s[i + 1].is_ascii_digit() {
                dot = true;
                i += 1;
                let fs = i;
                while i < s.len() && s[i].is_ascii_digit() {
                    i += 1;
                }
                frac = i - fs;
                digits.extend_from_slice(&s[fs..i]);
            }
            toks.push(Tok::Num { digits, frac, dot });
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < s.len() && (s[i].is_ascii_alphanumeric() || s[i] == b'_') {
                i += 1;
            }
            toks.push(Tok::Name(String::from_utf8_lossy(&s[st..i]).into_owned()));
        } else if b"+-*/^()=:".contains(&c) {
            toks.push(Tok::Op(c));
            i += 1;
        } else {
            return None;
        }
    }
    Some(toks)
}

struct Parser {
    t: Vec<Tok>,
    p: usize,
}

impl Parser {
    fn peek_op(&self, c: u8) -> bool {
        matches!(self.t.get(self.p), Some(Tok::Op(x)) if *x == c)
    }

    fn expr(&mut self) -> Option<Expr> {
        let mut l = self.term()?;
        loop {
            let op = if self.peek_op(b'+') {
                b'+'
            } else if self.peek_op(b'-') {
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
            let op = if self.peek_op(b'*') {
                b'*'
            } else if self.peek_op(b'/') {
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
        if self.peek_op(b'-') {
            self.p += 1;
            let f = self.factor()?;
            return Some(Expr::Neg(Box::new(f)));
        }
        self.power()
    }

    fn power(&mut self) -> Option<Expr> {
        let a = self.atom()?;
        if self.peek_op(b'^') {
            self.p += 1;
            let e = self.factor()?;
            return Some(Expr::Pow(Box::new(a), Box::new(e)));
        }
        Some(a)
    }

    fn atom(&mut self) -> Option<Expr> {
        let tok = self.t.get(self.p)?.clone();
        self.p += 1;
        match tok {
            Tok::Num { digits, frac, .. } => Some(Expr::Lit(lit(&digits, frac))),
            Tok::Name(name) => {
                if let Some(f) = func_of(&name) {
                    if !self.peek_op(b'(') {
                        return None;
                    }
                    self.p += 1;
                    let e = self.expr()?;
                    if !self.peek_op(b')') {
                        return None;
                    }
                    self.p += 1;
                    Some(Expr::Func(f, Box::new(e)))
                } else {
                    Some(Expr::Var(name))
                }
            }
            Tok::Op(b'(') => {
                let e = self.expr()?;
                if !self.peek_op(b')') {
                    return None;
                }
                self.p += 1;
                Some(e)
            }
            _ => None,
        }
    }
}

enum Stmt {
    Assign(String, Expr),
    Print(Expr, Option<usize>),
}

fn places_value(digits: &[u8]) -> usize {
    let mut v: usize = 0;
    for &c in digits {
        v = (v * 10 + (c - b'0') as usize).min(1000);
    }
    v
}

fn parse_stmt(toks: Vec<Tok>) -> Option<Stmt> {
    let is_assign = match (toks.get(0), toks.get(1)) {
        (Some(Tok::Name(n)), Some(Tok::Op(b'='))) => func_of(n).is_none(),
        _ => false,
    };
    if is_assign {
        let name = match &toks[0] {
            Tok::Name(n) => n.clone(),
            _ => return None,
        };
        let mut p = Parser { t: toks, p: 2 };
        let e = p.expr()?;
        if p.p != p.t.len() {
            return None;
        }
        return Some(Stmt::Assign(name, e));
    }
    let mut p = Parser { t: toks, p: 0 };
    let e = p.expr()?;
    let mut k = None;
    if p.peek_op(b':') {
        p.p += 1;
        let val = match p.t.get(p.p) {
            Some(Tok::Num { digits, dot: false, .. }) => Some(places_value(digits)),
            _ => None,
        }?;
        if val > 100 {
            return None;
        }
        k = Some(val);
        p.p += 1;
    }
    if p.p != p.t.len() {
        return None;
    }
    Some(Stmt::Print(e, k))
}

fn fmt_rat(v: &Rat) -> String {
    let mut s = String::new();
    if v.neg {
        s.push('-');
    }
    s.push_str(&to_dec(&v.n));
    if !is_one(&v.d) {
        s.push('/');
        s.push_str(&to_dec(&v.d));
    }
    s
}

fn fmt_places(v: &Rat, k: usize) -> String {
    let p = nat_pow(&[10], k as u64);
    let num = mul_nat(&v.n, &p);
    let (mut q, r) = divmod(&num, &v.d);
    let twice = add_nat(&r, &r);
    if cmp_nat(&twice, &v.d) != Ordering::Less {
        q = add_nat(&q, &[1]);
    }
    let neg = v.neg && !q.is_empty();
    let mut s = to_dec(&q);
    if k > 0 {
        while s.len() < k + 1 {
            s.insert(0, '0');
        }
        let idx = s.len() - k;
        s.insert(idx, '.');
    }
    if neg {
        format!("-{}", s)
    } else {
        s
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut env: HashMap<String, Rat> = HashMap::new();
    let mut out = String::new();
    for line in input.lines() {
        let toks = match tokenize(line.as_bytes()) {
            None => {
                out.push_str("ERROR syntax\n");
                continue;
            }
            Some(t) => t,
        };
        if toks.is_empty() {
            continue;
        }
        let stmt = match parse_stmt(toks) {
            None => {
                out.push_str("ERROR syntax\n");
                continue;
            }
            Some(s) => s,
        };
        match stmt {
            Stmt::Assign(name, e) => match eval(&e, &env) {
                Ok(v) => {
                    out.push_str(&fmt_rat(&v));
                    out.push('\n');
                    env.insert(name, v);
                }
                Err(m) => {
                    out.push_str("ERROR ");
                    out.push_str(&m);
                    out.push('\n');
                }
            },
            Stmt::Print(e, k) => match eval(&e, &env) {
                Ok(v) => {
                    match k {
                        None => out.push_str(&fmt_rat(&v)),
                        Some(k) => out.push_str(&fmt_places(&v, k)),
                    }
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
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```