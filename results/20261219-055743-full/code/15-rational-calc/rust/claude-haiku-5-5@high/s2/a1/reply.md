## Approach

Values are exact rationals stored as sign plus two arbitrary-precision magnitudes, kept in lowest terms with a positive denominator.

- **Bignums** are little-endian `Vec<u32>` with u64 intermediates. The operations are add, subtract, schoolbook multiply, Knuth algorithm D division, and small-divisor division. Decimal conversion divides by 10^9 repeatedly.
- **GCD** is Euclid's algorithm built on Knuth division. Each step costs time linear in the length, so reduction is roughly quadratic in the number of digits, as the spec requires.
- **Parsing** tokenizes the line (any stray character is a syntax error), then runs a recursive-descent parser that follows the grammar exactly. Unary minus sits between `*`/`/` and `^`, and the exponent of `^` is a `factor`, which gives right associativity and `2^-3`. The whole line is parsed before any evaluation, so a syntax error changes no variables.
- **Evaluation** walks the AST depth-first, left to right, so the first error matches the spec's ordering. For `^`, the checks run in the required order: non-integer exponent, then magnitude above 1000, then division by zero. Powers use square-and-multiply on numerator and denominator separately; these are coprime, so no reduction is needed.
- **Output** with `: K` computes `round(|a|·10^K / den)` with halves rounded up in magnitude. The sign is printed only when the rounded magnitude is nonzero, and the result is padded so there is always a digit before the point.

I checked the sample cases by hand against the expected output; the program itself has not been compiled or run.

```rust
use std::cmp::Ordering;
use std::collections::HashMap;
use std::io::{self, Read, Write};

type Big = Vec<u32>;

fn trim(mut v: Big) -> Big {
    while let Some(&0) = v.last() {
        v.pop();
    }
    v
}

fn from_u64(mut x: u64) -> Big {
    let mut v = Vec::new();
    while x > 0 {
        v.push(x as u32);
        x >>= 32;
    }
    v
}

fn to_u64(a: &Big) -> Option<u64> {
    if a.len() > 2 {
        return None;
    }
    let mut r: u64 = 0;
    for (i, &x) in a.iter().enumerate() {
        r |= (x as u64) << (32 * i);
    }
    Some(r)
}

fn cmp_big(a: &Big, b: &Big) -> Ordering {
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

fn add_big(a: &Big, b: &Big) -> Big {
    let (x, y) = if a.len() >= b.len() { (a, b) } else { (b, a) };
    let mut r = Vec::with_capacity(x.len() + 1);
    let mut carry = 0u64;
    for i in 0..x.len() {
        let s = x[i] as u64 + if i < y.len() { y[i] as u64 } else { 0 } + carry;
        r.push(s as u32);
        carry = s >> 32;
    }
    if carry > 0 {
        r.push(carry as u32);
    }
    trim(r)
}

// requires a >= b
fn sub_big(a: &Big, b: &Big) -> Big {
    let mut r = Vec::with_capacity(a.len());
    let mut borrow = 0i64;
    for i in 0..a.len() {
        let bi = if i < b.len() { b[i] as i64 } else { 0 };
        let mut d = a[i] as i64 - borrow - bi;
        if d < 0 {
            d += 1i64 << 32;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r.push(d as u32);
    }
    trim(r)
}

fn mul_big(a: &Big, b: &Big) -> Big {
    if a.is_empty() || b.is_empty() {
        return vec![];
    }
    let mut r = vec![0u32; a.len() + b.len()];
    for i in 0..a.len() {
        let mut carry = 0u64;
        let ai = a[i] as u64;
        for j in 0..b.len() {
            let t = ai * b[j] as u64 + r[i + j] as u64 + carry;
            r[i + j] = t as u32;
            carry = t >> 32;
        }
        let mut k = i + b.len();
        while carry > 0 {
            let t = r[k] as u64 + carry;
            r[k] = t as u32;
            carry = t >> 32;
            k += 1;
        }
    }
    trim(r)
}

fn mul_small_add(a: &Big, m: u32, add: u32) -> Big {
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
    trim(r)
}

fn divmod_small(a: &Big, d: u32) -> (Big, u32) {
    let mut q = vec![0u32; a.len()];
    let mut rem = 0u64;
    for i in (0..a.len()).rev() {
        let cur = (rem << 32) | a[i] as u64;
        q[i] = (cur / d as u64) as u32;
        rem = cur % d as u64;
    }
    (trim(q), rem as u32)
}

// Knuth algorithm D. b must be nonzero.
fn divmod(a: &Big, b: &Big) -> (Big, Big) {
    if cmp_big(a, b) == Ordering::Less {
        return (vec![], a.clone());
    }
    if b.len() == 1 {
        let (q, r) = divmod_small(a, b[0]);
        return (q, from_u64(r as u64));
    }
    let n = b.len();
    let m = a.len() - n;
    let s = b[n - 1].leading_zeros();
    let mut vn = vec![0u32; n];
    for i in 0..n {
        let cur = (b[i] as u64) << s;
        let prev = if i > 0 { (b[i - 1] as u64) >> (32 - s) } else { 0 };
        vn[i] = (cur as u32) | (prev as u32);
    }
    let mut un = vec![0u32; a.len() + 1];
    for i in 0..=a.len() {
        let cur = if i < a.len() { (a[i] as u64) << s } else { 0 };
        let prev = if i > 0 { (a[i - 1] as u64) >> (32 - s) } else { 0 };
        un[i] = (cur as u32) | (prev as u32);
    }
    const B: u64 = 1u64 << 32;
    let mut q = vec![0u32; m + 1];
    let vtop = vn[n - 1] as u64;
    let vsec = vn[n - 2] as u64;
    for j in (0..=m).rev() {
        let num = ((un[j + n] as u64) << 32) | un[j + n - 1] as u64;
        let mut qhat = num / vtop;
        let mut rhat = num % vtop;
        while qhat >= B || qhat * vsec > ((rhat << 32) | un[j + n - 2] as u64) {
            qhat -= 1;
            rhat += vtop;
            if rhat >= B {
                break;
            }
        }
        let mut k: i64 = 0;
        let mut t: i64;
        for i in 0..n {
            let p = qhat * vn[i] as u64;
            t = un[i + j] as i64 - k - (p & 0xffff_ffff) as i64;
            un[i + j] = t as u32;
            k = (p >> 32) as i64 - (t >> 32);
        }
        t = un[j + n] as i64 - k;
        un[j + n] = t as u32;
        q[j] = qhat as u32;
        if t < 0 {
            q[j] = q[j].wrapping_sub(1);
            let mut c: u64 = 0;
            for i in 0..n {
                let s2 = un[i + j] as u64 + vn[i] as u64 + c;
                un[i + j] = s2 as u32;
                c = s2 >> 32;
            }
            un[j + n] = un[j + n].wrapping_add(c as u32);
        }
    }
    let mut r = vec![0u32; n];
    for i in 0..n {
        r[i] = (((un[i] as u64) | ((un[i + 1] as u64) << 32)) >> s) as u32;
    }
    (trim(q), trim(r))
}

fn gcd(mut a: Big, mut b: Big) -> Big {
    while !b.is_empty() {
        let (_, r) = divmod(&a, &b);
        a = b;
        b = r;
    }
    a
}

fn from_dec(s: &str) -> Big {
    let mut a: Big = vec![];
    for c in s.bytes() {
        a = mul_small_add(&a, 10, (c - b'0') as u32);
    }
    a
}

fn pow10(k: usize) -> Big {
    let mut a: Big = vec![1];
    for _ in 0..k {
        a = mul_small_add(&a, 10, 0);
    }
    a
}

fn to_dec(a: &Big) -> String {
    if a.is_empty() {
        return "0".to_string();
    }
    let mut chunks = Vec::new();
    let mut cur = a.clone();
    while !cur.is_empty() {
        let (q, r) = divmod_small(&cur, 1_000_000_000);
        chunks.push(r);
        cur = q;
    }
    let mut s = format!("{}", chunks.last().unwrap());
    for c in chunks.iter().rev().skip(1) {
        s += &format!("{:09}", c);
    }
    s
}

fn is_one(a: &Big) -> bool {
    a.len() == 1 && a[0] == 1
}

#[derive(Clone)]
struct Rat {
    neg: bool,
    num: Big,
    den: Big,
}

fn make(neg: bool, num: Big, den: Big) -> Rat {
    if num.is_empty() {
        return Rat { neg: false, num, den: vec![1] };
    }
    if is_one(&den) {
        return Rat { neg, num, den };
    }
    let g = gcd(num.clone(), den.clone());
    if is_one(&g) {
        return Rat { neg, num, den };
    }
    let n2 = divmod(&num, &g).0;
    let d2 = divmod(&den, &g).0;
    Rat { neg, num: n2, den: d2 }
}

fn rat_int(neg: bool, mag: Big) -> Rat {
    make(neg, mag, vec![1])
}

fn neg_rat(a: &Rat) -> Rat {
    let neg = if a.num.is_empty() { false } else { !a.neg };
    Rat { neg, num: a.num.clone(), den: a.den.clone() }
}

fn add_rat(a: &Rat, b: &Rat) -> Rat {
    let n1 = mul_big(&a.num, &b.den);
    let n2 = mul_big(&b.num, &a.den);
    let den = mul_big(&a.den, &b.den);
    let (neg, num) = if a.neg == b.neg {
        (a.neg, add_big(&n1, &n2))
    } else {
        match cmp_big(&n1, &n2) {
            Ordering::Less => (b.neg, sub_big(&n2, &n1)),
            _ => (a.neg, sub_big(&n1, &n2)),
        }
    };
    make(neg, num, den)
}

fn mul_rat(a: &Rat, b: &Rat) -> Rat {
    make(a.neg != b.neg, mul_big(&a.num, &b.num), mul_big(&a.den, &b.den))
}

// b must be nonzero
fn div_rat(a: &Rat, b: &Rat) -> Rat {
    make(a.neg != b.neg, mul_big(&a.num, &b.den), mul_big(&a.den, &b.num))
}

fn pow_big(b: &Big, mut n: u64) -> Big {
    let mut result: Big = vec![1];
    let mut base = b.clone();
    while n > 0 {
        if n & 1 == 1 {
            result = mul_big(&result, &base);
        }
        n >>= 1;
        if n > 0 {
            base = mul_big(&base, &base);
        }
    }
    result
}

fn fmt_rat(a: &Rat) -> String {
    let mut s = String::new();
    if a.neg {
        s.push('-');
    }
    s += &to_dec(&a.num);
    if !is_one(&a.den) {
        s.push('/');
        s += &to_dec(&a.den);
    }
    s
}

fn fmt_places(a: &Rat, k: usize) -> String {
    let n = mul_big(&a.num, &pow10(k));
    let (mut q, r) = divmod(&n, &a.den);
    if cmp_big(&mul_small_add(&r, 2, 0), &a.den) != Ordering::Less {
        q = add_big(&q, &vec![1u32]);
    }
    let neg = a.neg && !q.is_empty();
    let mut s = to_dec(&q);
    let mut out = String::new();
    if neg {
        out.push('-');
    }
    if k == 0 {
        out += &s;
    } else {
        while s.len() < k + 1 {
            s.insert(0, '0');
        }
        let (ip, fp) = s.split_at(s.len() - k);
        out += ip;
        out.push('.');
        out += fp;
    }
    out
}

#[derive(Clone, Copy)]
enum Fk {
    Floor,
    Ceil,
    Round,
    Abs,
    Num,
    Den,
}

#[derive(Clone)]
enum Tok {
    Num { digits: String, frac: usize, has_dot: bool },
    Name(String),
    Func(Fk),
    Op(u8),
}

#[derive(Clone, Copy)]
enum BOp {
    Add,
    Sub,
    Mul,
    Div,
}

enum Ex {
    Num(Rat),
    Var(String),
    Neg(Box<Ex>),
    Bin(BOp, Box<Ex>, Box<Ex>),
    Func(Fk, Box<Ex>),
    Pow(Box<Ex>, Box<Ex>),
}

#[derive(Debug)]
enum Er {
    Syntax,
    Undef(String),
    DivZero,
    NonInt,
    TooLarge,
}

type R<T> = Result<T, Er>;

fn lex(b: &[u8]) -> Option<Vec<Tok>> {
    let mut t = Vec::new();
    let mut i = 0;
    let n = b.len();
    while i < n {
        let c = b[i];
        if c == b' ' || c == b'\t' {
            i += 1;
        } else if c.is_ascii_digit() {
            let mut digits: Vec<u8> = Vec::new();
            while i < n && b[i].is_ascii_digit() {
                digits.push(b[i]);
                i += 1;
            }
            let mut frac = 0usize;
            let mut has_dot = false;
            if i + 1 < n && b[i] == b'.' && b[i + 1].is_ascii_digit() {
                has_dot = true;
                i += 1;
                while i < n && b[i].is_ascii_digit() {
                    digits.push(b[i]);
                    frac += 1;
                    i += 1;
                }
            }
            t.push(Tok::Num { digits: String::from_utf8(digits).unwrap(), frac, has_dot });
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < n && (b[i].is_ascii_alphanumeric() || b[i] == b'_') {
                i += 1;
            }
            let name = String::from_utf8(b[st..i].to_vec()).unwrap();
            let tok = match name.as_str() {
                "floor" => Tok::Func(Fk::Floor),
                "ceil" => Tok::Func(Fk::Ceil),
                "round" => Tok::Func(Fk::Round),
                "abs" => Tok::Func(Fk::Abs),
                "num" => Tok::Func(Fk::Num),
                "den" => Tok::Func(Fk::Den),
                _ => Tok::Name(name.clone()),
            };
            t.push(tok);
        } else if b"+-*/^()=:".contains(&c) {
            t.push(Tok::Op(c));
            i += 1;
        } else {
            return None;
        }
    }
    Some(t)
}

struct P {
    t: Vec<Tok>,
    i: usize,
}

impl P {
    fn peek_op(&self, c: u8) -> bool {
        matches!(self.t.get(self.i), Some(Tok::Op(x)) if *x == c)
    }

    fn expect_op(&mut self, c: u8) -> R<()> {
        if self.peek_op(c) {
            self.i += 1;
            Ok(())
        } else {
            Err(Er::Syntax)
        }
    }

    fn expr(&mut self) -> R<Ex> {
        let mut l = self.term()?;
        loop {
            if self.peek_op(b'+') {
                self.i += 1;
                let r = self.term()?;
                l = Ex::Bin(BOp::Add, Box::new(l), Box::new(r));
            } else if self.peek_op(b'-') {
                self.i += 1;
                let r = self.term()?;
                l = Ex::Bin(BOp::Sub, Box::new(l), Box::new(r));
            } else {
                break;
            }
        }
        Ok(l)
    }

    fn term(&mut self) -> R<Ex> {
        let mut l = self.factor()?;
        loop {
            if self.peek_op(b'*') {
                self.i += 1;
                let r = self.factor()?;
                l = Ex::Bin(BOp::Mul, Box::new(l), Box::new(r));
            } else if self.peek_op(b'/') {
                self.i += 1;
                let r = self.factor()?;
                l = Ex::Bin(BOp::Div, Box::new(l), Box::new(r));
            } else {
                break;
            }
        }
        Ok(l)
    }

    fn factor(&mut self) -> R<Ex> {
        if self.peek_op(b'-') {
            self.i += 1;
            let e = self.factor()?;
            Ok(Ex::Neg(Box::new(e)))
        } else {
            self.power()
        }
    }

    fn power(&mut self) -> R<Ex> {
        let a = self.atom()?;
        if self.peek_op(b'^') {
            self.i += 1;
            let e = self.factor()?;
            Ok(Ex::Pow(Box::new(a), Box::new(e)))
        } else {
            Ok(a)
        }
    }

    fn atom(&mut self) -> R<Ex> {
        match self.t.get(self.i).cloned() {
            Some(Tok::Num { digits, frac, .. }) => {
                self.i += 1;
                Ok(Ex::Num(make(false, from_dec(&digits), pow10(frac))))
            }
            Some(Tok::Name(n)) => {
                self.i += 1;
                Ok(Ex::Var(n))
            }
            Some(Tok::Func(f)) => {
                self.i += 1;
                self.expect_op(b'(')?;
                let e = self.expr()?;
                self.expect_op(b')')?;
                Ok(Ex::Func(f, Box::new(e)))
            }
            Some(Tok::Op(b'(')) => {
                self.i += 1;
                let e = self.expr()?;
                self.expect_op(b')')?;
                Ok(e)
            }
            _ => Err(Er::Syntax),
        }
    }
}

fn places_value(digits: &str) -> Option<usize> {
    let t = digits.trim_start_matches('0');
    if t.len() > 3 {
        return None;
    }
    let v: usize = if t.is_empty() { 0 } else { t.parse().unwrap() };
    if v <= 100 { Some(v) } else { None }
}

fn parse_line(toks: Vec<Tok>) -> R<(Option<String>, Ex, Option<usize>)> {
    let mut p = P { t: toks, i: 0 };
    let mut target: Option<String> = None;
    if p.t.len() >= 2 {
        if let (Tok::Name(n), Tok::Op(b'=')) = (&p.t[0], &p.t[1]) {
            target = Some(n.clone());
            p.i = 2;
        }
    }
    let e = p.expr()?;
    let mut places = None;
    if target.is_none() && p.peek_op(b':') {
        p.i += 1;
        match p.t.get(p.i) {
            Some(Tok::Num { digits, has_dot: false, .. }) => {
                places = Some(places_value(digits).ok_or(Er::Syntax)?);
            }
            _ => return Err(Er::Syntax),
        }
        p.i += 1;
    }
    if p.i != p.t.len() {
        return Err(Er::Syntax);
    }
    Ok((target, e, places))
}

fn apply_func(f: Fk, a: &Rat) -> Rat {
    match f {
        Fk::Floor => {
            let (q, r) = divmod(&a.num, &a.den);
            if !a.neg {
                rat_int(false, q)
            } else if r.is_empty() {
                rat_int(true, q)
            } else {
                rat_int(true, add_big(&q, &vec![1u32]))
            }
        }
        Fk::Ceil => {
            let (q, r) = divmod(&a.num, &a.den);
            if !a.neg {
                if r.is_empty() {
                    rat_int(false, q)
                } else {
                    rat_int(false, add_big(&q, &vec![1u32]))
                }
            } else {
                rat_int(true, q)
            }
        }
        Fk::Round => {
            let t = add_big(&mul_small_add(&a.num, 2, 0), &a.den);
            let d2 = mul_small_add(&a.den, 2, 0);
            let (q, _) = divmod(&t, &d2);
            rat_int(a.neg, q)
        }
        Fk::Abs => rat_int(false, a.num.clone()),
        Fk::Num => rat_int(a.neg, a.num.clone()),
        Fk::Den => rat_int(false, a.den.clone()),
    }
}

fn eval(e: &Ex, vars: &HashMap<String, Rat>) -> R<Rat> {
    match e {
        Ex::Num(r) => Ok(r.clone()),
        Ex::Var(n) => match vars.get(n) {
            Some(v) => Ok(v.clone()),
            None => Err(Er::Undef(n.clone())),
        },
        Ex::Neg(a) => {
            let x = eval(a, vars)?;
            Ok(neg_rat(&x))
        }
        Ex::Bin(op, a, b) => {
            let x = eval(a, vars)?;
            let y = eval(b, vars)?;
            match op {
                BOp::Add => Ok(add_rat(&x, &y)),
                BOp::Sub => Ok(add_rat(&x, &neg_rat(&y))),
                BOp::Mul => Ok(mul_rat(&x, &y)),
                BOp::Div => {
                    if y.num.is_empty() {
                        Err(Er::DivZero)
                    } else {
                        Ok(div_rat(&x, &y))
                    }
                }
            }
        }
        Ex::Func(f, a) => {
            let x = eval(a, vars)?;
            Ok(apply_func(*f, &x))
        }
        Ex::Pow(a, b) => {
            let x = eval(a, vars)?;
            let y = eval(b, vars)?;
            if !is_one(&y.den) {
                return Err(Er::NonInt);
            }
            let n = match to_u64(&y.num) {
                Some(n) if n <= 1000 => n,
                _ => return Err(Er::TooLarge),
            };
            if n == 0 {
                return Ok(rat_int(false, vec![1]));
            }
            if x.num.is_empty() {
                if y.neg {
                    return Err(Er::DivZero);
                }
                return Ok(rat_int(false, vec![]));
            }
            let an = pow_big(&x.num, n);
            let ad = pow_big(&x.den, n);
            let neg = x.neg && n % 2 == 1;
            if !y.neg {
                Ok(make(neg, an, ad))
            } else {
                Ok(make(neg, ad, an))
            }
        }
    }
}

fn err_msg(e: &Er) -> String {
    match e {
        Er::Syntax => "ERROR syntax".to_string(),
        Er::Undef(n) => format!("ERROR undefined variable {}", n),
        Er::DivZero => "ERROR division by zero".to_string(),
        Er::NonInt => "ERROR non-integer exponent".to_string(),
        Er::TooLarge => "ERROR exponent too large".to_string(),
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut vars: HashMap<String, Rat> = HashMap::new();
    let mut out = String::new();
    for line in input.lines() {
        let b = line.as_bytes();
        if b.iter().all(|&c| c == b' ' || c == b'\t') {
            continue;
        }
        let toks = match lex(b) {
            Some(t) => t,
            None => {
                out += "ERROR syntax\n";
                continue;
            }
        };
        let (target, expr, places) = match parse_line(toks) {
            Ok(x) => x,
            Err(_) => {
                out += "ERROR syntax\n";
                continue;
            }
        };
        match eval(&expr, &vars) {
            Err(e) => {
                out += &err_msg(&e);
                out.push('\n');
            }
            Ok(v) => {
                let s = match places {
                    Some(k) => fmt_places(&v, k),
                    None => fmt_rat(&v),
                };
                if let Some(name) = target {
                    vars.insert(name, v);
                }
                out += &s;
                out.push('\n');
            }
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```