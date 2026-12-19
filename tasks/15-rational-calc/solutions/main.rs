//! Exact rational calculator (standard library only, hand-written bigint).
use std::cmp::Ordering;
use std::collections::HashMap;
use std::fmt;
use std::io::{self, Read, Write};

// ---------------------------------------------------------------- magnitudes

/// Little-endian base-2^32 limbs without leading zero limbs; zero is empty.
type Mag = Vec<u32>;

fn trim(mut a: Mag) -> Mag {
    while a.last() == Some(&0) {
        a.pop();
    }
    a
}

fn from_u64(x: u64) -> Mag {
    trim(vec![x as u32, (x >> 32) as u32])
}

fn is_one(a: &[u32]) -> bool {
    a == [1]
}

fn cmp_mag(a: &[u32], b: &[u32]) -> Ordering {
    a.len()
        .cmp(&b.len())
        .then_with(|| a.iter().rev().cmp(b.iter().rev()))
}

fn limb(a: &[u32], i: usize) -> u64 {
    a.get(i).copied().unwrap_or(0) as u64
}

fn add_mag(a: &[u32], b: &[u32]) -> Mag {
    let (x, y) = if a.len() >= b.len() { (a, b) } else { (b, a) };
    let mut r = Vec::with_capacity(x.len() + 1);
    let mut carry = 0u64;
    for (i, &xi) in x.iter().enumerate() {
        carry += xi as u64 + limb(y, i);
        r.push(carry as u32);
        carry >>= 32;
    }
    r.push(carry as u32);
    trim(r)
}

/// a - b, requires a >= b.
fn sub_mag(a: &[u32], b: &[u32]) -> Mag {
    let mut r = Vec::with_capacity(a.len());
    let mut borrow = 0u64;
    for (i, &ai) in a.iter().enumerate() {
        let t = (ai as u64).wrapping_sub(limb(b, i)).wrapping_sub(borrow);
        r.push(t as u32);
        borrow = t >> 63;
    }
    trim(r)
}

fn mul_mag(a: &[u32], b: &[u32]) -> Mag {
    if a.is_empty() || b.is_empty() {
        return Mag::new();
    }
    let mut r = vec![0u32; a.len() + b.len()];
    for (i, &ai) in a.iter().enumerate() {
        if ai == 0 {
            continue;
        }
        let mut carry = 0u64;
        for (j, &bj) in b.iter().enumerate() {
            // at most (2^32-1)^2 + 2 * (2^32-1) = 2^64 - 1
            let t = ai as u64 * bj as u64 + r[i + j] as u64 + carry;
            r[i + j] = t as u32;
            carry = t >> 32;
        }
        r[i + b.len()] = carry as u32;
    }
    trim(r)
}

fn pow_mag(base: &[u32], mut e: u32) -> Mag {
    let mut result = from_u64(1);
    let mut b = base.to_vec();
    while e > 0 {
        if e & 1 == 1 {
            result = mul_mag(&result, &b);
        }
        e >>= 1;
        if e > 0 {
            b = mul_mag(&b, &b);
        }
    }
    result
}

/// a = a * m + add
fn mul_small_add(a: &mut Mag, m: u32, add: u32) {
    let mut carry = add as u64;
    for x in a.iter_mut() {
        let t = *x as u64 * m as u64 + carry;
        *x = t as u32;
        carry = t >> 32;
    }
    if carry != 0 {
        a.push(carry as u32);
    }
}

/// a /= d, returning the remainder.
fn div_small(a: &mut Mag, d: u32) -> u32 {
    let mut rem = 0u64;
    for x in a.iter_mut().rev() {
        let cur = (rem << 32) | *x as u64;
        *x = (cur / d as u64) as u32;
        rem = cur % d as u64;
    }
    while a.last() == Some(&0) {
        a.pop();
    }
    rem as u32
}

/// a * 2^s (s < 32) as exactly a.len() + 1 limbs.
fn shl_limbs(a: &[u32], s: u32) -> Vec<u32> {
    let mut r = Vec::with_capacity(a.len() + 1);
    let mut carry = 0u32;
    for &x in a {
        let w = (x as u64) << s;
        r.push(w as u32 | carry);
        carry = (w >> 32) as u32;
    }
    r.push(carry);
    r
}

/// (a / b, a % b) by Knuth's algorithm D; b must be nonzero.
fn divmod_mag(a: &[u32], b: &[u32]) -> (Mag, Mag) {
    if cmp_mag(a, b) == Ordering::Less {
        return (Mag::new(), a.to_vec());
    }
    if b.len() == 1 {
        let mut q = a.to_vec();
        let r = div_small(&mut q, b[0]);
        return (q, from_u64(r as u64));
    }
    let n = b.len();
    let m = a.len() - n;
    let s = b[n - 1].leading_zeros();
    let mut vn = shl_limbs(b, s);
    vn.pop(); // the top limb of b is normalized, so nothing spills over
    let mut un = shl_limbs(a, s);
    let mut q = vec![0u32; m + 1];
    let (v1, v2) = (vn[n - 1] as u64, vn[n - 2] as u64);
    for j in (0..=m).rev() {
        let num = (un[j + n] as u64) << 32 | un[j + n - 1] as u64;
        let mut qhat = num / v1;
        let mut rhat = num % v1;
        while qhat >> 32 != 0 || qhat * v2 > (rhat << 32 | un[j + n - 2] as u64) {
            qhat -= 1;
            rhat += v1;
            if rhat >> 32 != 0 {
                break;
            }
        }
        // un[j..=j+n] -= qhat * vn
        let mut carry = 0u64;
        let mut borrow = 0u64;
        for i in 0..n {
            let p = qhat * vn[i] as u64 + carry;
            carry = p >> 32;
            let t = (un[i + j] as u64)
                .wrapping_sub(p & 0xFFFF_FFFF)
                .wrapping_sub(borrow);
            un[i + j] = t as u32;
            borrow = t >> 63;
        }
        let t = (un[j + n] as u64).wrapping_sub(carry).wrapping_sub(borrow);
        un[j + n] = t as u32;
        if t >> 63 != 0 {
            // qhat was one too large: add vn back
            qhat -= 1;
            let mut c = 0u64;
            for i in 0..n {
                c += un[i + j] as u64 + vn[i] as u64;
                un[i + j] = c as u32;
                c >>= 32;
            }
            un[j + n] = un[j + n].wrapping_add(c as u32);
        }
        q[j] = qhat as u32;
    }
    let r = (0..n)
        .map(|i| ((un[i] as u64 | (un[i + 1] as u64) << 32) >> s) as u32)
        .collect();
    (trim(q), trim(r))
}

fn bit_len(a: &[u32]) -> usize {
    a.last()
        .map_or(0, |&top| a.len() * 32 - top.leading_zeros() as usize)
}

/// floor(a / 2^k), assumed to fit in 64 bits.
fn bits_at(a: &[u32], k: usize) -> u64 {
    let idx = k / 32;
    let w = (0..3)
        .rev()
        .fold(0u128, |w, t| w << 32 | limb(a, idx + t) as u128);
    (w >> (k % 32)) as u64
}

/// x*u + y*v, known to be nonnegative and at most u.
fn lincomb(u: &[u32], v: &[u32], x: i64, y: i64) -> Mag {
    let mut r = Vec::with_capacity(u.len());
    let mut c = 0i128;
    for (i, &ui) in u.iter().enumerate() {
        c += x as i128 * ui as i128 + y as i128 * limb(v, i) as i128;
        r.push(c as u32);
        c >>= 32; // arithmetic shift
    }
    trim(r)
}

/// Lehmer's gcd (Knuth 4.5.2, algorithm L) on 62-bit leading parts: each round
/// simulates many Euclid steps on single words and applies them with two linear
/// combinations, so the whole gcd is quadratic in the length.
fn gcd_mag(x: &[u32], y: &[u32]) -> Mag {
    let (mut u, mut v) = if cmp_mag(x, y) == Ordering::Less {
        (y.to_vec(), x.to_vec())
    } else {
        (x.to_vec(), y.to_vec())
    };
    loop {
        if v.is_empty() {
            return u;
        }
        if v.len() <= 2 {
            let mut a = limb(&v, 0) | limb(&v, 1) << 32;
            let mut b =
                u.iter()
                    .rev()
                    .fold(0u128, |r, &d| (r << 32 | d as u128) % a as u128) as u64;
            while b != 0 {
                (a, b) = (b, a % b);
            }
            return from_u64(a);
        }
        let k = bit_len(&u) - 62;
        let mut uh = bits_at(&u, k) as i64;
        let mut vh = bits_at(&v, k) as i64;
        let (mut a, mut b, mut c, mut d) = (1i64, 0i64, 0i64, 1i64);
        loop {
            let (d1, d2) = (vh + c, vh + d);
            let (n1, n2) = (uh + a, uh + b);
            if d1 <= 0 || d2 <= 0 || n1 < 0 || n2 < 0 {
                break;
            }
            let q = n1 / d1;
            if q != n2 / d2 {
                break;
            }
            (a, c) = (c, a - q * c);
            (b, d) = (d, b - q * d);
            (uh, vh) = (vh, uh - q * vh);
        }
        if b == 0 {
            // no progress on the leading words: one full division step
            let (_, r) = divmod_mag(&u, &v);
            u = std::mem::replace(&mut v, r);
        } else {
            let t = lincomb(&u, &v, a, b);
            v = lincomb(&u, &v, c, d);
            u = t;
        }
    }
}

fn to_dec(a: &[u32]) -> String {
    if a.is_empty() {
        return "0".to_string();
    }
    let mut t = a.to_vec();
    let mut chunks = Vec::new();
    while !t.is_empty() {
        chunks.push(div_small(&mut t, 1_000_000_000));
    }
    let mut s = chunks.pop().unwrap().to_string();
    for c in chunks.iter().rev() {
        s.push_str(&format!("{c:09}"));
    }
    s
}

fn pow10(k: usize) -> Mag {
    let mut r = from_u64(1);
    for _ in 0..k {
        mul_small_add(&mut r, 10, 0);
    }
    r
}

/// floor((2n + d) / 2d): n/d rounded to the nearest integer, halves up.
fn round_mag(n: &[u32], d: &[u32]) -> Mag {
    divmod_mag(&add_mag(&add_mag(n, n), d), &add_mag(d, d)).0
}

// ---------------------------------------------------------------- rationals

/// In lowest terms with den > 0; zero is 0/1 and never negative.
#[derive(Clone)]
struct Rat {
    neg: bool,
    num: Mag,
    den: Mag,
}

impl Rat {
    fn int(neg: bool, num: Mag) -> Rat {
        Rat {
            neg: neg && !num.is_empty(),
            num,
            den: from_u64(1),
        }
    }

    /// Reduces num/den (den nonzero).
    fn new(neg: bool, num: Mag, den: Mag) -> Rat {
        if num.is_empty() || is_one(&den) {
            return Rat::int(neg, num);
        }
        let g = gcd_mag(&num, &den);
        if is_one(&g) {
            return Rat { neg, num, den };
        }
        Rat {
            neg,
            num: divmod_mag(&num, &g).0,
            den: divmod_mag(&den, &g).0,
        }
    }

    fn literal(text: &str) -> Rat {
        let mut num = Mag::new();
        for c in text.bytes().filter(|&c| c != b'.') {
            mul_small_add(&mut num, 10, (c - b'0') as u32);
        }
        let places = text.find('.').map_or(0, |dot| text.len() - dot - 1);
        Rat::new(false, num, pow10(places))
    }

    fn is_zero(&self) -> bool {
        self.num.is_empty()
    }

    fn negated(mut self) -> Rat {
        self.neg = !self.neg && !self.is_zero();
        self
    }

    fn add(&self, other: &Rat) -> Rat {
        let x = mul_mag(&self.num, &other.den);
        let y = mul_mag(&other.num, &self.den);
        let den = mul_mag(&self.den, &other.den);
        if self.neg == other.neg {
            return Rat::new(self.neg, add_mag(&x, &y), den);
        }
        match cmp_mag(&x, &y) {
            Ordering::Less => Rat::new(other.neg, sub_mag(&y, &x), den),
            _ => Rat::new(self.neg, sub_mag(&x, &y), den),
        }
    }

    fn mul(&self, other: &Rat) -> Rat {
        Rat::new(
            self.neg != other.neg,
            mul_mag(&self.num, &other.num),
            mul_mag(&self.den, &other.den),
        )
    }

    fn div(&self, other: &Rat) -> Result<Rat, EvalError> {
        if other.is_zero() {
            return Err(EvalError::DivisionByZero);
        }
        Ok(Rat::new(
            self.neg != other.neg,
            mul_mag(&self.num, &other.den),
            mul_mag(&self.den, &other.num),
        ))
    }

    fn pow(&self, exp: &Rat) -> Result<Rat, EvalError> {
        if !is_one(&exp.den) {
            return Err(EvalError::NonIntegerExponent);
        }
        if exp.num.len() > 1 || exp.num.first().is_some_and(|&e| e > 1000) {
            return Err(EvalError::ExponentTooLarge);
        }
        let e = exp.num.first().copied().unwrap_or(0);
        if e == 0 {
            return Ok(Rat::int(false, from_u64(1)));
        }
        if exp.neg && self.is_zero() {
            return Err(EvalError::DivisionByZero);
        }
        // a power of a reduced fraction is reduced
        let (pn, pd) = (pow_mag(&self.num, e), pow_mag(&self.den, e));
        let neg = self.neg && e & 1 == 1;
        let (num, den) = if exp.neg { (pd, pn) } else { (pn, pd) };
        Ok(Rat { neg, num, den })
    }

    /// floor(self) if !up, ceil(self) if up
    fn floor_ceil(&self, up: bool) -> Rat {
        let (mut q, r) = divmod_mag(&self.num, &self.den);
        if !r.is_empty() && self.neg != up {
            q = add_mag(&q, &[1]);
        }
        Rat::int(self.neg, q)
    }

    fn round(&self) -> Rat {
        Rat::int(self.neg, round_mag(&self.num, &self.den))
    }

    /// The value rounded to k decimal places, halves away from zero.
    fn to_places(&self, k: usize) -> String {
        let r = round_mag(&mul_mag(&self.num, &pow10(k)), &self.den);
        let mut digits = to_dec(&r);
        let sign = if self.neg && !r.is_empty() { "-" } else { "" };
        if k == 0 {
            return format!("{sign}{digits}");
        }
        if digits.len() < k + 1 {
            digits.insert_str(0, &"0".repeat(k + 1 - digits.len()));
        }
        let (int_part, frac_part) = digits.split_at(digits.len() - k);
        format!("{sign}{int_part}.{frac_part}")
    }
}

impl fmt::Display for Rat {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        if self.neg {
            f.write_str("-")?;
        }
        f.write_str(&to_dec(&self.num))?;
        if !is_one(&self.den) {
            write!(f, "/{}", to_dec(&self.den))?;
        }
        Ok(())
    }
}

enum EvalError {
    Undefined(String),
    DivisionByZero,
    NonIntegerExponent,
    ExponentTooLarge,
}

impl fmt::Display for EvalError {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            EvalError::Undefined(name) => write!(f, "undefined variable {name}"),
            EvalError::DivisionByZero => f.write_str("division by zero"),
            EvalError::NonIntegerExponent => f.write_str("non-integer exponent"),
            EvalError::ExponentTooLarge => f.write_str("exponent too large"),
        }
    }
}

// ---------------------------------------------------------------- lexer / parser

#[derive(Clone, Copy, PartialEq)]
enum Tok<'a> {
    Num(&'a str),
    Name(&'a str),
    Op(u8),
    End,
}

struct SyntaxError;

const FUNCTIONS: [&str; 6] = ["floor", "ceil", "round", "abs", "num", "den"];

fn is_func(name: &str) -> bool {
    FUNCTIONS.contains(&name)
}

/// Tokens of the line followed by `Tok::End`.
fn lex(s: &str) -> Result<Vec<Tok<'_>>, SyntaxError> {
    let b = s.as_bytes();
    let is_name_char = |c: u8| c.is_ascii_alphanumeric() || c == b'_';
    let mut toks = Vec::new();
    let mut i = 0;
    while i < b.len() {
        let c = b[i];
        let mut j = i + 1;
        if c == b' ' || c == b'\t' {
            i = j;
            continue;
        }
        let tok = if c.is_ascii_digit() {
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            if j + 1 < b.len() && b[j] == b'.' && b[j + 1].is_ascii_digit() {
                j += 2;
                while j < b.len() && b[j].is_ascii_digit() {
                    j += 1;
                }
            }
            Tok::Num(&s[i..j])
        } else if c.is_ascii_alphabetic() || c == b'_' {
            while j < b.len() && is_name_char(b[j]) {
                j += 1;
            }
            Tok::Name(&s[i..j])
        } else if b"+-*/^()=:".contains(&c) {
            Tok::Op(c)
        } else {
            return Err(SyntaxError);
        };
        toks.push(tok);
        i = j;
    }
    toks.push(Tok::End);
    Ok(toks)
}

enum Node<'a> {
    Num(&'a str),
    Var(&'a str),
    Neg(Box<Node<'a>>),
    Bin(u8, Box<Node<'a>>, Box<Node<'a>>),
    Func(&'a str, Box<Node<'a>>),
}

type ParseResult<'a> = Result<Node<'a>, SyntaxError>;

struct Parser<'a> {
    toks: Vec<Tok<'a>>,
    pos: usize,
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Tok<'a> {
        self.toks[self.pos]
    }

    fn expect(&mut self, op: u8) -> Result<(), SyntaxError> {
        if self.peek() != Tok::Op(op) {
            return Err(SyntaxError);
        }
        self.pos += 1;
        Ok(())
    }

    fn expr(&mut self) -> ParseResult<'a> {
        let mut left = self.term()?;
        while let Tok::Op(op @ (b'+' | b'-')) = self.peek() {
            self.pos += 1;
            left = Node::Bin(op, Box::new(left), Box::new(self.term()?));
        }
        Ok(left)
    }

    fn term(&mut self) -> ParseResult<'a> {
        let mut left = self.factor()?;
        while let Tok::Op(op @ (b'*' | b'/')) = self.peek() {
            self.pos += 1;
            left = Node::Bin(op, Box::new(left), Box::new(self.factor()?));
        }
        Ok(left)
    }

    fn factor(&mut self) -> ParseResult<'a> {
        if self.peek() == Tok::Op(b'-') {
            self.pos += 1;
            return Ok(Node::Neg(Box::new(self.factor()?)));
        }
        self.power()
    }

    fn power(&mut self) -> ParseResult<'a> {
        let base = self.atom()?;
        if self.peek() != Tok::Op(b'^') {
            return Ok(base);
        }
        self.pos += 1;
        Ok(Node::Bin(b'^', Box::new(base), Box::new(self.factor()?)))
    }

    fn atom(&mut self) -> ParseResult<'a> {
        let tok = self.peek();
        self.pos += 1;
        match tok {
            Tok::Num(text) => Ok(Node::Num(text)),
            Tok::Name(name) if !is_func(name) => Ok(Node::Var(name)),
            Tok::Name(name) => {
                self.expect(b'(')?;
                let arg = self.expr()?;
                self.expect(b')')?;
                Ok(Node::Func(name, Box::new(arg)))
            }
            Tok::Op(b'(') => {
                let e = self.expr()?;
                self.expect(b')')?;
                Ok(e)
            }
            _ => Err(SyntaxError),
        }
    }
}

/// PLACES: a NUMBER without '.' whose value is at most 100.
fn parse_places(tok: Tok) -> Result<usize, SyntaxError> {
    match tok {
        Tok::Num(text) if !text.contains('.') => {
            let digits = text.trim_start_matches('0');
            match digits.parse::<usize>() {
                _ if digits.is_empty() => Ok(0),
                Ok(k) if digits.len() <= 3 && k <= 100 => Ok(k),
                _ => Err(SyntaxError),
            }
        }
        _ => Err(SyntaxError),
    }
}

struct Statement<'a> {
    target: Option<&'a str>,
    expr: Node<'a>,
    places: Option<usize>,
}

fn parse_statement(toks: Vec<Tok<'_>>) -> Result<Statement<'_>, SyntaxError> {
    let mut target = None;
    let mut start = 0;
    if let (Tok::Name(name), Tok::Op(b'=')) = (toks[0], toks[1]) {
        if !is_func(name) {
            target = Some(name);
            start = 2;
        }
    }
    let mut p = Parser { toks, pos: start };
    let expr = p.expr()?;
    let mut places = None;
    if target.is_none() && p.peek() == Tok::Op(b':') {
        places = Some(parse_places(p.toks[p.pos + 1])?);
        p.pos += 2;
    }
    if p.peek() != Tok::End {
        return Err(SyntaxError);
    }
    Ok(Statement {
        target,
        expr,
        places,
    })
}

// ---------------------------------------------------------------- evaluation

struct Calc {
    vars: HashMap<String, Rat>,
}

impl Calc {
    /// Left to right, depth first; the first error stops the evaluation.
    fn eval(&self, node: &Node) -> Result<Rat, EvalError> {
        Ok(match node {
            Node::Num(text) => Rat::literal(text),
            Node::Var(name) => match self.vars.get(*name) {
                Some(v) => v.clone(),
                None => return Err(EvalError::Undefined(name.to_string())),
            },
            Node::Neg(arg) => self.eval(arg)?.negated(),
            Node::Func(name, arg) => {
                let a = self.eval(arg)?;
                match *name {
                    "floor" => a.floor_ceil(false),
                    "ceil" => a.floor_ceil(true),
                    "round" => a.round(),
                    "abs" => Rat { neg: false, ..a },
                    "num" => Rat::int(a.neg, a.num),
                    _ => Rat::int(false, a.den),
                }
            }
            Node::Bin(op, left, right) => {
                let a = self.eval(left)?;
                let b = self.eval(right)?;
                match op {
                    b'+' => a.add(&b),
                    b'-' => a.add(&b.negated()),
                    b'*' => a.mul(&b),
                    b'/' => a.div(&b)?,
                    _ => a.pow(&b)?,
                }
            }
        })
    }

    /// The output line, or None for a blank line.
    fn run_line(&mut self, line: &str) -> Option<String> {
        let toks = match lex(line) {
            Ok(toks) if toks.len() == 1 => return None,
            Ok(toks) => toks,
            Err(SyntaxError) => return Some("ERROR syntax".to_string()),
        };
        let Ok(st) = parse_statement(toks) else {
            return Some("ERROR syntax".to_string());
        };
        let v = match self.eval(&st.expr) {
            Ok(v) => v,
            Err(e) => return Some(format!("ERROR {e}")),
        };
        Some(match (st.target, st.places) {
            (Some(name), _) => {
                let s = v.to_string();
                self.vars.insert(name.to_string(), v);
                s
            }
            (None, Some(k)) => v.to_places(k),
            (None, None) => v.to_string(),
        })
    }
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut calc = Calc {
        vars: HashMap::new(),
    };
    let mut out = String::new();
    for line in input.split_terminator('\n') {
        if let Some(res) = calc.run_line(line) {
            out.push_str(&res);
            out.push('\n');
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
