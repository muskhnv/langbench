The program has three stages: a lexer, a recursive-descent parser that also enforces the static rules, and a tree-walking interpreter.

**Lexer**
- It reads tokens left to right, always taking the longest match.
- It stops at the first invalid token (a bad character or a literal above 9223372036854775807). The parser can never accept such a token, so it reports it unless an earlier token already failed.

**Parser and syntax errors**
- The parser fails at exactly the first token that cannot extend a valid program, and that token's line is reported.
- If input runs out while something is still expected, the line of the last token is reported.
- Assignment statements are parsed as an expression first. A following `=` is accepted only if the statement started with an identifier and the result is a variable with zero or more indexes. Otherwise the error is at the `=`, so `(a) = 1;` and `f()[0] = 1;` fail there.
- The static rules are checked at the token named in the rule:
  - loop depth for `break` / `continue`;
  - inside a function for `return`;
  - a set of function names for duplicate definitions;
  - one set of names per block for duplicate `let`s and parameters.

**Interpreter**
- Arrays are `Rc<RefCell<Vec<V>>>`, so assignment and argument passing share the same array. `==` on arrays compares identity.
- Each function call gets its own list of scopes, so a function cannot see top-level or caller variables.
- Errors carry the line of the token they belong to.
- Evaluation order and the order of checks follow the spec, including the step-by-step order for indexed assignment and for calls.
- Printing detects cycles by keeping a stack of the arrays currently being printed.
- The interpreter runs in a thread with a 1 GB stack so recursion up to the 1000-call limit cannot overflow the Rust stack.
- It exits with `process::exit` right after printing, so deeply nested arrays are never dropped recursively.

```rust
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};
use std::rc::Rc;

#[derive(Clone, PartialEq, Debug)]
enum T { Int(i64), Id(String), Kw(&'static str), Op(&'static str), Bad }
struct Tok { t: T, line: usize }

const KWS: [&str; 11] = ["fn","let","if","else","while","break","continue","return","print","array","len"];
const OPS2: [&str; 6] = ["==","!=","<=",">=","&&","||"];
const OPS1: [&str; 17] = ["+","-","*","/","%","<",">","!","=","(",")","[","]","{","}",",",";"];

fn lex(src: &[u8]) -> Vec<Tok> {
    let mut i = 0; let mut line = 1; let mut v = vec![];
    while i < src.len() {
        let c = src[i];
        if c == b'\n' { line += 1; i += 1; continue; }
        if c == b' ' || c == b'\t' { i += 1; continue; }
        if c == b'#' { while i < src.len() && src[i] != b'\n' { i += 1; } continue; }
        if c.is_ascii_digit() {
            let s = i;
            while i < src.len() && src[i].is_ascii_digit() { i += 1; }
            let mut val: i128 = 0; let mut bad = false;
            for &d in &src[s..i] { val = val * 10 + (d - b'0') as i128; if val > i64::MAX as i128 { bad = true; break; } }
            if bad { v.push(Tok { t: T::Bad, line }); return v; }
            v.push(Tok { t: T::Int(val as i64), line });
            continue;
        }
        if c.is_ascii_alphabetic() || c == b'_' {
            let s = i;
            while i < src.len() && (src[i].is_ascii_alphanumeric() || src[i] == b'_') { i += 1; }
            let w = std::str::from_utf8(&src[s..i]).unwrap();
            if let Some(k) = KWS.iter().find(|k| **k == w) { v.push(Tok { t: T::Kw(k), line }); }
            else { v.push(Tok { t: T::Id(w.to_string()), line }); }
            continue;
        }
        if i + 1 < src.len() {
            let two = &src[i..i + 2];
            if let Some(o) = OPS2.iter().find(|o| o.as_bytes() == two) {
                v.push(Tok { t: T::Op(o), line }); i += 2; continue;
            }
        }
        if let Some(o) = OPS1.iter().find(|o| o.as_bytes()[0] == c) {
            v.push(Tok { t: T::Op(o), line }); i += 1; continue;
        }
        v.push(Tok { t: T::Bad, line });
        return v;
    }
    v
}

#[derive(Clone, Copy, PartialEq)]
enum Op { Or, And, Eq, Ne, Lt, Le, Gt, Ge, Add, Sub, Mul, Div, Mod }

enum Expr {
    Int(i64),
    Var(usize, usize),
    Call(usize, usize, Vec<Expr>),
    Array(Box<Expr>, usize),
    Len(Box<Expr>, usize),
    List(Vec<Expr>),
    Index(Box<Expr>, Box<Expr>, usize),
    Neg(Box<Expr>, usize),
    Not(Box<Expr>, usize),
    Bin(Op, Box<Expr>, Box<Expr>, usize),
}

enum Stmt {
    Let(usize, Expr),
    Assign(usize, usize, Vec<(Expr, usize)>, Expr),
    ExprS(Expr),
    Print(Expr),
    If(Expr, usize, Vec<Stmt>, Option<Vec<Stmt>>),
    While(Expr, usize, Vec<Stmt>),
    Break,
    Continue,
    Return(Option<Expr>),
    Block(Vec<Stmt>),
}

struct Func { params: Vec<usize>, body: Vec<Stmt> }

type PR<X> = Result<X, usize>;

struct P<'a> {
    toks: &'a [Tok],
    pos: usize,
    names: HashMap<String, usize>,
    scopes: Vec<HashSet<usize>>,
    loop_depth: usize,
    in_func: bool,
    funcs: HashMap<usize, Func>,
}

fn is_target(e: &Expr) -> bool {
    match e { Expr::Var(..) => true, Expr::Index(b, _, _) => is_target(b), _ => false }
}
fn into_target(e: Expr, out: &mut Vec<(Expr, usize)>) -> (usize, usize) {
    match e {
        Expr::Var(id, l) => (id, l),
        Expr::Index(b, i, l) => { let r = into_target(*b, out); out.push((*i, l)); r }
        _ => unreachable!(),
    }
}

impl<'a> P<'a> {
    fn peek(&self) -> Option<&'a T> { self.toks.get(self.pos).map(|t| &t.t) }
    fn err(&self) -> usize {
        if self.pos < self.toks.len() { self.toks[self.pos].line } else { self.toks.last().map(|t| t.line).unwrap_or(1) }
    }
    fn line(&self) -> usize { self.toks[self.pos].line }
    fn is_op(&self, s: &str) -> bool { matches!(self.peek(), Some(T::Op(o)) if *o == s) }
    fn is_kw(&self, s: &str) -> bool { matches!(self.peek(), Some(T::Kw(o)) if *o == s) }
    fn expect_op(&mut self, s: &str) -> PR<usize> {
        if self.is_op(s) { let l = self.line(); self.pos += 1; Ok(l) } else { Err(self.err()) }
    }
    fn intern(&mut self, n: &str) -> usize {
        if let Some(&i) = self.names.get(n) { return i; }
        let i = self.names.len(); self.names.insert(n.to_string(), i); i
    }
    fn parse_ident(&mut self) -> PR<(usize, usize)> {
        if let Some(T::Id(n)) = self.peek() {
            let l = self.line(); self.pos += 1;
            Ok((self.intern(n), l))
        } else { Err(self.err()) }
    }

    fn program(&mut self) -> PR<Vec<Stmt>> {
        let mut out = vec![];
        self.scopes.push(HashSet::new());
        while self.pos < self.toks.len() {
            if self.is_kw("fn") { self.funcdef()?; } else { out.push(self.stmt()?); }
        }
        Ok(out)
    }

    fn funcdef(&mut self) -> PR<()> {
        self.pos += 1;
        let (name, nl) = self.parse_ident()?;
        if self.funcs.contains_key(&name) { return Err(nl); }
        self.expect_op("(")?;
        let mut params = vec![];
        let mut set = HashSet::new();
        if !self.is_op(")") {
            loop {
                let (p, pl) = self.parse_ident()?;
                if !set.insert(p) { return Err(pl); }
                params.push(p);
                if self.is_op(",") { self.pos += 1; } else { break; }
            }
        }
        self.expect_op(")")?;
        self.expect_op("{")?;
        let saved = std::mem::replace(&mut self.scopes, vec![set]);
        self.in_func = true;
        let mut body = vec![];
        while !self.is_op("}") {
            if self.pos >= self.toks.len() { return Err(self.err()); }
            body.push(self.stmt()?);
        }
        self.pos += 1;
        self.in_func = false;
        self.scopes = saved;
        self.funcs.insert(name, Func { params, body });
        Ok(())
    }

    fn block(&mut self) -> PR<Vec<Stmt>> {
        self.expect_op("{")?;
        self.scopes.push(HashSet::new());
        let mut body = vec![];
        while !self.is_op("}") {
            if self.pos >= self.toks.len() { return Err(self.err()); }
            body.push(self.stmt()?);
        }
        self.pos += 1;
        self.scopes.pop();
        Ok(body)
    }

    fn ifstmt(&mut self) -> PR<Stmt> {
        let l = self.line(); self.pos += 1;
        self.expect_op("(")?;
        let c = self.expr()?;
        self.expect_op(")")?;
        let th = self.block()?;
        let mut el = None;
        if self.is_kw("else") {
            self.pos += 1;
            if self.is_kw("if") { el = Some(vec![self.ifstmt()?]); } else { el = Some(self.block()?); }
        }
        Ok(Stmt::If(c, l, th, el))
    }

    fn stmt(&mut self) -> PR<Stmt> {
        if self.pos >= self.toks.len() { return Err(self.err()); }
        if self.is_kw("let") {
            self.pos += 1;
            let (id, l) = self.parse_ident()?;
            if !self.scopes.last_mut().unwrap().insert(id) { return Err(l); }
            self.expect_op("=")?;
            let e = self.expr()?;
            self.expect_op(";")?;
            return Ok(Stmt::Let(id, e));
        }
        if self.is_kw("print") {
            self.pos += 1;
            let e = self.expr()?;
            self.expect_op(";")?;
            return Ok(Stmt::Print(e));
        }
        if self.is_kw("if") { return self.ifstmt(); }
        if self.is_kw("while") {
            let l = self.line(); self.pos += 1;
            self.expect_op("(")?;
            let c = self.expr()?;
            self.expect_op(")")?;
            self.loop_depth += 1;
            let b = self.block()?;
            self.loop_depth -= 1;
            return Ok(Stmt::While(c, l, b));
        }
        if self.is_kw("break") || self.is_kw("continue") {
            let brk = self.is_kw("break");
            if self.loop_depth == 0 { return Err(self.line()); }
            self.pos += 1;
            self.expect_op(";")?;
            return Ok(if brk { Stmt::Break } else { Stmt::Continue });
        }
        if self.is_kw("return") {
            if !self.in_func { return Err(self.line()); }
            self.pos += 1;
            if self.is_op(";") { self.pos += 1; return Ok(Stmt::Return(None)); }
            let e = self.expr()?;
            self.expect_op(";")?;
            return Ok(Stmt::Return(Some(e)));
        }
        if self.is_op("{") { return Ok(Stmt::Block(self.block()?)); }
        let start_ident = matches!(self.peek(), Some(T::Id(_)));
        let e = self.expr()?;
        if self.is_op("=") && start_ident && is_target(&e) {
            self.pos += 1;
            let rhs = self.expr()?;
            self.expect_op(";")?;
            let mut idx = vec![];
            let (id, l) = into_target(e, &mut idx);
            return Ok(Stmt::Assign(id, l, idx, rhs));
        }
        self.expect_op(";")?;
        Ok(Stmt::ExprS(e))
    }

    fn expr(&mut self) -> PR<Expr> {
        let mut l = self.and()?;
        while self.is_op("||") {
            let line = self.line(); self.pos += 1;
            let r = self.and()?;
            l = Expr::Bin(Op::Or, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn and(&mut self) -> PR<Expr> {
        let mut l = self.equality()?;
        while self.is_op("&&") {
            let line = self.line(); self.pos += 1;
            let r = self.equality()?;
            l = Expr::Bin(Op::And, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn equality(&mut self) -> PR<Expr> {
        let l = self.relation()?;
        let op = if self.is_op("==") { Op::Eq } else if self.is_op("!=") { Op::Ne } else { return Ok(l) };
        let line = self.line(); self.pos += 1;
        let r = self.relation()?;
        Ok(Expr::Bin(op, Box::new(l), Box::new(r), line))
    }
    fn relation(&mut self) -> PR<Expr> {
        let l = self.sum()?;
        let op = if self.is_op("<") { Op::Lt } else if self.is_op("<=") { Op::Le }
            else if self.is_op(">") { Op::Gt } else if self.is_op(">=") { Op::Ge } else { return Ok(l) };
        let line = self.line(); self.pos += 1;
        let r = self.sum()?;
        Ok(Expr::Bin(op, Box::new(l), Box::new(r), line))
    }
    fn sum(&mut self) -> PR<Expr> {
        let mut l = self.product()?;
        loop {
            let op = if self.is_op("+") { Op::Add } else if self.is_op("-") { Op::Sub } else { break };
            let line = self.line(); self.pos += 1;
            let r = self.product()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn product(&mut self) -> PR<Expr> {
        let mut l = self.unary()?;
        loop {
            let op = if self.is_op("*") { Op::Mul } else if self.is_op("/") { Op::Div } else if self.is_op("%") { Op::Mod } else { break };
            let line = self.line(); self.pos += 1;
            let r = self.unary()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn unary(&mut self) -> PR<Expr> {
        if self.is_op("-") {
            let line = self.line(); self.pos += 1;
            let e = self.unary()?;
            return Ok(Expr::Neg(Box::new(e), line));
        }
        if self.is_op("!") {
            let line = self.line(); self.pos += 1;
            let e = self.unary()?;
            return Ok(Expr::Not(Box::new(e), line));
        }
        self.postfix()
    }
    fn postfix(&mut self) -> PR<Expr> {
        let mut p = self.primary()?;
        while self.is_op("[") {
            let line = self.line(); self.pos += 1;
            let i = self.expr()?;
            self.expect_op("]")?;
            p = Expr::Index(Box::new(p), Box::new(i), line);
        }
        Ok(p)
    }
    fn args(&mut self, close: &str) -> PR<Vec<Expr>> {
        let mut v = vec![];
        if self.is_op(close) { self.pos += 1; return Ok(v); }
        loop {
            v.push(self.expr()?);
            if self.is_op(",") { self.pos += 1; } else { self.expect_op(close)?; break; }
        }
        Ok(v)
    }
    fn primary(&mut self) -> PR<Expr> {
        match self.peek() {
            Some(T::Int(v)) => { self.pos += 1; Ok(Expr::Int(*v)) }
            Some(T::Id(_)) => {
                let (id, l) = self.parse_ident()?;
                if self.is_op("(") {
                    self.pos += 1;
                    let a = self.args(")")?;
                    Ok(Expr::Call(id, l, a))
                } else { Ok(Expr::Var(id, l)) }
            }
            Some(T::Kw(k)) if *k == "array" || *k == "len" => {
                let isarr = *k == "array";
                let l = self.line(); self.pos += 1;
                self.expect_op("(")?;
                let e = self.expr()?;
                self.expect_op(")")?;
                Ok(if isarr { Expr::Array(Box::new(e), l) } else { Expr::Len(Box::new(e), l) })
            }
            Some(T::Op(o)) if *o == "(" => {
                self.pos += 1;
                let e = self.expr()?;
                self.expect_op(")")?;
                Ok(e)
            }
            Some(T::Op(o)) if *o == "[" => {
                self.pos += 1;
                let a = self.args("]")?;
                Ok(Expr::List(a))
            }
            _ => Err(self.err()),
        }
    }
}

#[derive(Clone)]
enum V { I(i64), A(Rc<RefCell<Vec<V>>>) }
enum Flow { N, B, C, R(V) }
struct RErr { line: usize, kind: &'static str }
type RR<X> = Result<X, RErr>;
fn rt(line: usize, kind: &'static str) -> RErr { RErr { line, kind } }
type Frame = Vec<Vec<(usize, V)>>;

fn lookup(f: &mut Frame, id: usize) -> Option<&mut V> {
    for sc in f.iter_mut().rev() {
        for (n, v) in sc.iter_mut() { if *n == id { return Some(v); } }
    }
    None
}

fn index(b: V, i: V, l: usize) -> RR<V> {
    match (b, i) {
        (V::A(a), V::I(i)) => {
            let a = a.borrow();
            if i < 0 || i as usize >= a.len() { Err(rt(l, "index out of range")) } else { Ok(a[i as usize].clone()) }
        }
        _ => Err(rt(l, "type error")),
    }
}

fn fmt(v: &V, out: &mut String, stack: &mut Vec<*const RefCell<Vec<V>>>) {
    match v {
        V::I(x) => out.push_str(&x.to_string()),
        V::A(a) => {
            let p = Rc::as_ptr(a);
            if stack.contains(&p) { out.push_str("[...]"); return; }
            stack.push(p);
            out.push('[');
            for (k, e) in a.borrow().iter().enumerate() {
                if k > 0 { out.push_str(", "); }
                fmt(e, out, stack);
            }
            out.push(']');
            stack.pop();
        }
    }
}

struct Interp { funcs: Vec<Option<Rc<Func>>>, out: String, depth: usize }

impl Interp {
    fn exec_stmts(&mut self, ss: &[Stmt], f: &mut Frame) -> RR<Flow> {
        for s in ss {
            match self.exec(s, f)? { Flow::N => {}, o => return Ok(o) }
        }
        Ok(Flow::N)
    }
    fn exec_block(&mut self, ss: &[Stmt], f: &mut Frame) -> RR<Flow> {
        f.push(vec![]);
        let r = self.exec_stmts(ss, f);
        f.pop();
        r
    }
    fn exec(&mut self, s: &Stmt, f: &mut Frame) -> RR<Flow> {
        match s {
            Stmt::Let(id, e) => { let v = self.eval(e, f)?; f.last_mut().unwrap().push((*id, v)); }
            Stmt::Assign(id, vl, idxs, rhs) => {
                if idxs.is_empty() {
                    if lookup(f, *id).is_none() { return Err(rt(*vl, "undefined variable")); }
                    let v = self.eval(rhs, f)?;
                    *lookup(f, *id).unwrap() = v;
                } else {
                    let mut cur = match lookup(f, *id) { Some(v) => v.clone(), None => return Err(rt(*vl, "undefined variable")) };
                    let k = idxs.len();
                    for (ie, il) in &idxs[..k - 1] {
                        let iv = self.eval(ie, f)?;
                        cur = index(cur, iv, *il)?;
                    }
                    let (le, ll) = &idxs[k - 1];
                    let iv = self.eval(le, f)?;
                    let v = self.eval(rhs, f)?;
                    match (cur, iv) {
                        (V::A(a), V::I(i)) => {
                            let mut a = a.borrow_mut();
                            if i < 0 || i as usize >= a.len() { return Err(rt(*ll, "index out of range")); }
                            a[i as usize] = v;
                        }
                        _ => return Err(rt(*ll, "type error")),
                    }
                }
            }
            Stmt::ExprS(e) => { self.eval(e, f)?; }
            Stmt::Print(e) => {
                let v = self.eval(e, f)?;
                let mut st = vec![];
                fmt(&v, &mut self.out, &mut st);
                self.out.push('\n');
            }
            Stmt::If(c, l, th, el) => {
                match self.eval(c, f)? {
                    V::I(x) => {
                        if x != 0 { return self.exec_block(th, f); }
                        if let Some(e) = el { return self.exec_block(e, f); }
                    }
                    _ => return Err(rt(*l, "type error")),
                }
            }
            Stmt::While(c, l, body) => {
                loop {
                    match self.eval(c, f)? {
                        V::I(0) => break,
                        V::I(_) => {}
                        _ => return Err(rt(*l, "type error")),
                    }
                    match self.exec_block(body, f)? {
                        Flow::B => break,
                        Flow::R(v) => return Ok(Flow::R(v)),
                        _ => {}
                    }
                }
            }
            Stmt::Break => return Ok(Flow::B),
            Stmt::Continue => return Ok(Flow::C),
            Stmt::Return(e) => {
                let v = match e { Some(e) => self.eval(e, f)?, None => V::I(0) };
                return Ok(Flow::R(v));
            }
            Stmt::Block(b) => return self.exec_block(b, f),
        }
        Ok(Flow::N)
    }

    fn eval(&mut self, e: &Expr, f: &mut Frame) -> RR<V> {
        Ok(match e {
            Expr::Int(v) => V::I(*v),
            Expr::Var(id, l) => match lookup(f, *id) { Some(v) => v.clone(), None => return Err(rt(*l, "undefined variable")) },
            Expr::Call(id, l, args) => {
                let func = match self.funcs.get(*id).cloned().flatten() { Some(x) => x, None => return Err(rt(*l, "undefined function")) };
                if func.params.len() != args.len() { return Err(rt(*l, "wrong argument count")); }
                let mut vals = Vec::with_capacity(args.len());
                for a in args { vals.push(self.eval(a, f)?); }
                if self.depth >= 1000 { return Err(rt(*l, "stack overflow")); }
                let sc: Vec<(usize, V)> = func.params.iter().cloned().zip(vals).collect();
                let mut nf: Frame = vec![sc];
                self.depth += 1;
                let r = self.exec_stmts(&func.body, &mut nf);
                self.depth -= 1;
                match r? { Flow::R(v) => v, _ => V::I(0) }
            }
            Expr::Array(e, l) => match self.eval(e, f)? {
                V::I(n) => { if n < 0 { return Err(rt(*l, "negative size")); } V::A(Rc::new(RefCell::new(vec![V::I(0); n as usize]))) }
                _ => return Err(rt(*l, "type error")),
            },
            Expr::Len(e, l) => match self.eval(e, f)? {
                V::A(a) => V::I(a.borrow().len() as i64),
                _ => return Err(rt(*l, "type error")),
            },
            Expr::List(es) => {
                let mut v = Vec::with_capacity(es.len());
                for x in es { v.push(self.eval(x, f)?); }
                V::A(Rc::new(RefCell::new(v)))
            }
            Expr::Index(b, i, l) => {
                let bv = self.eval(b, f)?;
                let iv = self.eval(i, f)?;
                index(bv, iv, *l)?
            }
            Expr::Neg(e, l) => match self.eval(e, f)? {
                V::I(x) => V::I(x.checked_neg().ok_or(rt(*l, "overflow"))?),
                _ => return Err(rt(*l, "type error")),
            },
            Expr::Not(e, l) => match self.eval(e, f)? {
                V::I(x) => V::I((x == 0) as i64),
                _ => return Err(rt(*l, "type error")),
            },
            Expr::Bin(op, a, b, l) => {
                let l = *l;
                if *op == Op::And || *op == Op::Or {
                    let x = match self.eval(a, f)? { V::I(x) => x, _ => return Err(rt(l, "type error")) };
                    if *op == Op::And && x == 0 { return Ok(V::I(0)); }
                    if *op == Op::Or && x != 0 { return Ok(V::I(1)); }
                    let y = match self.eval(b, f)? { V::I(y) => y, _ => return Err(rt(l, "type error")) };
                    return Ok(V::I((y != 0) as i64));
                }
                let av = self.eval(a, f)?;
                let bv = self.eval(b, f)?;
                if *op == Op::Eq || *op == Op::Ne {
                    let eq = match (&av, &bv) {
                        (V::I(x), V::I(y)) => x == y,
                        (V::A(x), V::A(y)) => Rc::ptr_eq(x, y),
                        _ => return Err(rt(l, "type error")),
                    };
                    return Ok(V::I(if *op == Op::Eq { eq } else { !eq } as i64));
                }
                let (x, y) = match (av, bv) { (V::I(x), V::I(y)) => (x, y), _ => return Err(rt(l, "type error")) };
                let of = || rt(l, "overflow");
                V::I(match op {
                    Op::Lt => (x < y) as i64,
                    Op::Le => (x <= y) as i64,
                    Op::Gt => (x > y) as i64,
                    Op::Ge => (x >= y) as i64,
                    Op::Add => x.checked_add(y).ok_or_else(of)?,
                    Op::Sub => x.checked_sub(y).ok_or_else(of)?,
                    Op::Mul => x.checked_mul(y).ok_or_else(of)?,
                    Op::Div => { if y == 0 { return Err(rt(l, "division by zero")); } x.checked_div(y).ok_or_else(of)? }
                    Op::Mod => { if y == 0 { return Err(rt(l, "division by zero")); } x.wrapping_rem(y) }
                    _ => unreachable!(),
                })
            }
        })
    }
}

fn run() {
    let mut src = Vec::new();
    std::io::stdin().read_to_end(&mut src).unwrap();
    let toks = lex(&src);
    let mut p = P { toks: &toks, pos: 0, names: HashMap::new(), scopes: vec![], loop_depth: 0, in_func: false, funcs: HashMap::new() };
    let stdout = std::io::stdout();
    let mut so = stdout.lock();
    let prog = match p.program() {
        Ok(x) => x,
        Err(l) => {
            writeln!(so, "SYNTAX ERROR line {}", l).unwrap();
            so.flush().unwrap();
            std::process::exit(0);
        }
    };
    let mut funcs: Vec<Option<Rc<Func>>> = (0..p.names.len()).map(|_| None).collect();
    for (k, v) in p.funcs.drain() { funcs[k] = Some(Rc::new(v)); }
    let mut it = Interp { funcs, out: String::new(), depth: 0 };
    let mut frame: Frame = vec![vec![]];
    let r = it.exec_stmts(&prog, &mut frame);
    so.write_all(it.out.as_bytes()).unwrap();
    if let Err(e) = r {
        writeln!(so, "RUNTIME ERROR line {}: {}", e.line, e.kind).unwrap();
    }
    so.flush().unwrap();
    std::process::exit(0);
}

fn main() {
    let h = std::thread::Builder::new().stack_size(1 << 30).spawn(run).unwrap();
    let _ = h.join();
}
```