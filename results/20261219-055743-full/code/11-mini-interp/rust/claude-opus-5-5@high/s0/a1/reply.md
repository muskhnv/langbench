The solution has three parts: a lexer, a single-pass recursive-descent parser that also enforces the static rules, and a tree-walking interpreter.

**Lexer**
- It stops at the first invalid token, either a bad character or an integer literal above the 64-bit limit.
- It appends an EOF token that carries the line of the last real token.

**Parser and syntax-error lines**
- The parser looks only at the current token and reports an error at the first token it cannot accept. That token is the first one no valid program can start with.
- If the program ends too early, the EOF token is the one rejected, which gives the line of the last real token.
- Static rules are checked at the offending token: `break`/`continue` outside a loop, `return` outside a function, duplicate function names, duplicate parameters, and a duplicate `let` in the same block.
- Assignment targets are handled by parsing an expression first. If an `=` follows, the statement must start with an identifier and the expression must be a variable followed only by indexes; otherwise the error is at the `=`.

**Interpreter**
- Each function call gets its own variable stack. A block records the stack length on entry and truncates back to it on exit, so lookup searches from the innermost scope outward within the current call only.
- Arrays are `Rc<RefCell<Vec<Value>>>`, so assignment, `let`, arguments and return values share the same array.
- When printing, a stack of pointers to the arrays currently being printed detects cycles and prints `[...]`.
- The program runs on a thread with a large stack so 1000 nested calls do not overflow the native stack.

```rust
use std::collections::{HashMap, HashSet};
use std::rc::Rc;
use std::cell::RefCell;
use std::io::{self, Read, Write};

#[derive(Clone, Copy, PartialEq, Debug)]
enum T { Int(i64), Ident(usize), Fn, Let, If, Else, While, Break, Continue, Return, Print, Array, Len,
  Plus, Minus, Star, Slash, Percent, EqEq, Ne, Lt, Le, Gt, Ge, AndAnd, OrOr, Not, Assign,
  LParen, RParen, LBrack, RBrack, LBrace, RBrace, Comma, Semi, Invalid, Eof }

struct Tok { t: T, line: usize }

fn lex(src: &[u8], names: &mut HashMap<String, usize>) -> Vec<Tok> {
    let mut toks = vec![];
    let mut i = 0; let mut line = 1; let n = src.len();
    while i < n {
        let c = src[i];
        if c == b'\n' { line += 1; i += 1; continue; }
        if c == b' ' || c == b'\t' || c == b'\r' { i += 1; continue; }
        if c == b'#' { while i < n && src[i] != b'\n' { i += 1; } continue; }
        if c.is_ascii_digit() {
            let mut v: Option<i64> = Some(0);
            while i < n && src[i].is_ascii_digit() {
                let d = (src[i] - b'0') as i64;
                v = v.and_then(|x| x.checked_mul(10)).and_then(|x| x.checked_add(d));
                i += 1;
            }
            match v { Some(x) => toks.push(Tok { t: T::Int(x), line }), None => { toks.push(Tok { t: T::Invalid, line }); break; } }
            continue;
        }
        if c.is_ascii_alphabetic() || c == b'_' {
            let s = i;
            while i < n && (src[i].is_ascii_alphanumeric() || src[i] == b'_') { i += 1; }
            let w = std::str::from_utf8(&src[s..i]).unwrap();
            let t = match w {
                "fn" => T::Fn, "let" => T::Let, "if" => T::If, "else" => T::Else, "while" => T::While,
                "break" => T::Break, "continue" => T::Continue, "return" => T::Return, "print" => T::Print,
                "array" => T::Array, "len" => T::Len,
                _ => { let l = names.len(); let id = *names.entry(w.to_string()).or_insert(l); T::Ident(id) }
            };
            toks.push(Tok { t, line });
            continue;
        }
        let nx = if i + 1 < n { src[i + 1] } else { 0 };
        let (t, len) = match c {
            b'+' => (T::Plus, 1), b'-' => (T::Minus, 1), b'*' => (T::Star, 1), b'/' => (T::Slash, 1),
            b'%' => (T::Percent, 1),
            b'=' => if nx == b'=' { (T::EqEq, 2) } else { (T::Assign, 1) },
            b'!' => if nx == b'=' { (T::Ne, 2) } else { (T::Not, 1) },
            b'<' => if nx == b'=' { (T::Le, 2) } else { (T::Lt, 1) },
            b'>' => if nx == b'=' { (T::Ge, 2) } else { (T::Gt, 1) },
            b'&' => if nx == b'&' { (T::AndAnd, 2) } else { (T::Invalid, 1) },
            b'|' => if nx == b'|' { (T::OrOr, 2) } else { (T::Invalid, 1) },
            b'(' => (T::LParen, 1), b')' => (T::RParen, 1), b'[' => (T::LBrack, 1), b']' => (T::RBrack, 1),
            b'{' => (T::LBrace, 1), b'}' => (T::RBrace, 1), b',' => (T::Comma, 1), b';' => (T::Semi, 1),
            _ => (T::Invalid, 1),
        };
        toks.push(Tok { t, line });
        i += len;
        if t == T::Invalid { break; }
    }
    let ll = toks.last().map(|t| t.line).unwrap_or(1);
    toks.push(Tok { t: T::Eof, line: ll });
    toks
}

#[derive(Clone, Copy, PartialEq)]
enum Op { Add, Sub, Mul, Div, Mod, Eq, Ne, Lt, Le, Gt, Ge, And, Or }

enum Expr {
    Int(i64),
    Var(usize, usize),
    Call(usize, Vec<Expr>, usize),
    ArrayNew(Box<Expr>, usize),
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
    Expr(Expr),
    Print(Expr),
    If(Expr, usize, Vec<Stmt>, Option<Vec<Stmt>>),
    While(Expr, usize, Vec<Stmt>),
    Break, Continue,
    Return(Option<Expr>),
    Block(Vec<Stmt>),
}

struct Func { params: Vec<usize>, body: Vec<Stmt> }

type PR<X> = Result<X, usize>;

struct Parser<'a> {
    toks: &'a [Tok], pos: usize, loop_depth: usize, in_fn: bool,
    lets: Vec<HashSet<usize>>, fnames: HashSet<usize>, funcs: Vec<(usize, Rc<Func>)>,
}

fn to_target(e: Expr, idx: &mut Vec<(Expr, usize)>) -> Option<(usize, usize)> {
    match e {
        Expr::Var(n, l) => Some((n, l)),
        Expr::Index(b, i, l) => { let r = to_target(*b, idx)?; idx.push((*i, l)); Some(r) }
        _ => None,
    }
}

impl<'a> Parser<'a> {
    fn peek(&self) -> T { self.toks[self.pos].t }
    fn line(&self) -> usize { self.toks[self.pos].line }
    fn err<X>(&self) -> PR<X> { Err(self.line()) }
    fn expect(&mut self, t: T) -> PR<usize> {
        if self.peek() == t { let l = self.line(); self.pos += 1; Ok(l) } else { self.err() }
    }
    fn program(&mut self) -> PR<Vec<Stmt>> {
        let mut v = vec![];
        self.lets.push(HashSet::new());
        while self.peek() != T::Eof {
            if self.peek() == T::Fn { self.funcdef()?; } else { v.push(self.statement()?); }
        }
        Ok(v)
    }
    fn funcdef(&mut self) -> PR<()> {
        self.pos += 1;
        let name = match self.peek() { T::Ident(n) => n, _ => return self.err() };
        if self.fnames.contains(&name) { return self.err(); }
        self.fnames.insert(name);
        self.pos += 1;
        self.expect(T::LParen)?;
        let mut params = vec![]; let mut set = HashSet::new();
        if let T::Ident(p) = self.peek() {
            set.insert(p); params.push(p); self.pos += 1;
            while self.peek() == T::Comma {
                self.pos += 1;
                match self.peek() {
                    T::Ident(p) => { if !set.insert(p) { return self.err(); } params.push(p); self.pos += 1; }
                    _ => return self.err(),
                }
            }
        }
        self.expect(T::RParen)?;
        self.in_fn = true;
        let body = self.block(set)?;
        self.in_fn = false;
        self.funcs.push((name, Rc::new(Func { params, body })));
        Ok(())
    }
    fn block(&mut self, init: HashSet<usize>) -> PR<Vec<Stmt>> {
        self.expect(T::LBrace)?;
        self.lets.push(init);
        let mut v = vec![];
        while self.peek() != T::RBrace { v.push(self.statement()?); }
        self.pos += 1;
        self.lets.pop();
        Ok(v)
    }
    fn ifstmt(&mut self) -> PR<Stmt> {
        let line = self.line(); self.pos += 1;
        self.expect(T::LParen)?;
        let c = self.expr()?;
        self.expect(T::RParen)?;
        let th = self.block(HashSet::new())?;
        let mut els = None;
        if self.peek() == T::Else {
            self.pos += 1;
            if self.peek() == T::If { els = Some(vec![self.ifstmt()?]); } else { els = Some(self.block(HashSet::new())?); }
        }
        Ok(Stmt::If(c, line, th, els))
    }
    fn statement(&mut self) -> PR<Stmt> {
        match self.peek() {
            T::Let => {
                self.pos += 1;
                let name = match self.peek() { T::Ident(n) => n, _ => return self.err() };
                if !self.lets.last_mut().unwrap().insert(name) { return self.err(); }
                self.pos += 1;
                self.expect(T::Assign)?;
                let e = self.expr()?;
                self.expect(T::Semi)?;
                Ok(Stmt::Let(name, e))
            }
            T::Print => { self.pos += 1; let e = self.expr()?; self.expect(T::Semi)?; Ok(Stmt::Print(e)) }
            T::If => self.ifstmt(),
            T::While => {
                let line = self.line(); self.pos += 1;
                self.expect(T::LParen)?;
                let c = self.expr()?;
                self.expect(T::RParen)?;
                self.loop_depth += 1;
                let b = self.block(HashSet::new())?;
                self.loop_depth -= 1;
                Ok(Stmt::While(c, line, b))
            }
            T::Break | T::Continue => {
                if self.loop_depth == 0 { return self.err(); }
                let t = self.peek(); self.pos += 1;
                self.expect(T::Semi)?;
                Ok(if t == T::Break { Stmt::Break } else { Stmt::Continue })
            }
            T::Return => {
                if !self.in_fn { return self.err(); }
                self.pos += 1;
                if self.peek() == T::Semi { self.pos += 1; return Ok(Stmt::Return(None)); }
                let e = self.expr()?;
                self.expect(T::Semi)?;
                Ok(Stmt::Return(Some(e)))
            }
            T::LBrace => Ok(Stmt::Block(self.block(HashSet::new())?)),
            _ => {
                let start_ident = matches!(self.peek(), T::Ident(_));
                let e = self.expr()?;
                if self.peek() == T::Assign {
                    if !start_ident { return self.err(); }
                    let mut idx = vec![];
                    let (n, l) = match to_target(e, &mut idx) { Some(r) => r, None => return self.err() };
                    self.pos += 1;
                    let rhs = self.expr()?;
                    self.expect(T::Semi)?;
                    Ok(Stmt::Assign(n, l, idx, rhs))
                } else {
                    self.expect(T::Semi)?;
                    Ok(Stmt::Expr(e))
                }
            }
        }
    }
    fn expr(&mut self) -> PR<Expr> {
        let mut l = self.and()?;
        while self.peek() == T::OrOr {
            let line = self.line(); self.pos += 1;
            let r = self.and()?;
            l = Expr::Bin(Op::Or, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn and(&mut self) -> PR<Expr> {
        let mut l = self.equality()?;
        while self.peek() == T::AndAnd {
            let line = self.line(); self.pos += 1;
            let r = self.equality()?;
            l = Expr::Bin(Op::And, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn equality(&mut self) -> PR<Expr> {
        let l = self.relation()?;
        let op = match self.peek() { T::EqEq => Op::Eq, T::Ne => Op::Ne, _ => return Ok(l) };
        let line = self.line(); self.pos += 1;
        let r = self.relation()?;
        Ok(Expr::Bin(op, Box::new(l), Box::new(r), line))
    }
    fn relation(&mut self) -> PR<Expr> {
        let l = self.sum()?;
        let op = match self.peek() { T::Lt => Op::Lt, T::Le => Op::Le, T::Gt => Op::Gt, T::Ge => Op::Ge, _ => return Ok(l) };
        let line = self.line(); self.pos += 1;
        let r = self.sum()?;
        Ok(Expr::Bin(op, Box::new(l), Box::new(r), line))
    }
    fn sum(&mut self) -> PR<Expr> {
        let mut l = self.product()?;
        loop {
            let op = match self.peek() { T::Plus => Op::Add, T::Minus => Op::Sub, _ => return Ok(l) };
            let line = self.line(); self.pos += 1;
            let r = self.product()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
    }
    fn product(&mut self) -> PR<Expr> {
        let mut l = self.unary()?;
        loop {
            let op = match self.peek() { T::Star => Op::Mul, T::Slash => Op::Div, T::Percent => Op::Mod, _ => return Ok(l) };
            let line = self.line(); self.pos += 1;
            let r = self.unary()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
    }
    fn unary(&mut self) -> PR<Expr> {
        match self.peek() {
            T::Minus => { let line = self.line(); self.pos += 1; let e = self.unary()?; Ok(Expr::Neg(Box::new(e), line)) }
            T::Not => { let line = self.line(); self.pos += 1; let e = self.unary()?; Ok(Expr::Not(Box::new(e), line)) }
            _ => self.postfix(),
        }
    }
    fn postfix(&mut self) -> PR<Expr> {
        let mut e = self.primary()?;
        while self.peek() == T::LBrack {
            let line = self.line(); self.pos += 1;
            let i = self.expr()?;
            self.expect(T::RBrack)?;
            e = Expr::Index(Box::new(e), Box::new(i), line);
        }
        Ok(e)
    }
    fn args(&mut self) -> PR<Vec<Expr>> {
        let mut v = vec![self.expr()?];
        while self.peek() == T::Comma { self.pos += 1; v.push(self.expr()?); }
        Ok(v)
    }
    fn primary(&mut self) -> PR<Expr> {
        match self.peek() {
            T::Int(v) => { self.pos += 1; Ok(Expr::Int(v)) }
            T::Ident(n) => {
                let line = self.line(); self.pos += 1;
                if self.peek() == T::LParen {
                    self.pos += 1;
                    let a = if self.peek() == T::RParen { vec![] } else { self.args()? };
                    self.expect(T::RParen)?;
                    Ok(Expr::Call(n, a, line))
                } else { Ok(Expr::Var(n, line)) }
            }
            T::Array | T::Len => {
                let t = self.peek();
                let line = self.line(); self.pos += 1;
                self.expect(T::LParen)?;
                let e = self.expr()?;
                self.expect(T::RParen)?;
                Ok(if t == T::Array { Expr::ArrayNew(Box::new(e), line) } else { Expr::Len(Box::new(e), line) })
            }
            T::LParen => { self.pos += 1; let e = self.expr()?; self.expect(T::RParen)?; Ok(e) }
            T::LBrack => {
                self.pos += 1;
                if self.peek() == T::RBrack { self.pos += 1; return Ok(Expr::List(vec![])); }
                let a = self.args()?;
                self.expect(T::RBrack)?;
                Ok(Expr::List(a))
            }
            _ => self.err(),
        }
    }
}

#[derive(Clone)]
enum Value { Int(i64), Arr(Rc<RefCell<Vec<Value>>>) }

struct RtErr { line: usize, kind: &'static str }
fn re<X>(line: usize, kind: &'static str) -> Result<X, RtErr> { Err(RtErr { line, kind }) }

enum Flow { Normal, Break, Continue, Ret(Value) }

struct Env { vars: Vec<(usize, Value)> }

struct Interp { funcs: Vec<Option<Rc<Func>>>, out: String, depth: usize }

fn index(a: &Value, i: &Value, line: usize) -> Result<Value, RtErr> {
    match (a, i) {
        (Value::Arr(r), Value::Int(k)) => {
            let v = r.borrow();
            if *k < 0 || (*k as u64) >= v.len() as u64 { re(line, "index out of range") } else { Ok(v[*k as usize].clone()) }
        }
        _ => re(line, "type error"),
    }
}

fn fmt(v: &Value, out: &mut String, stack: &mut Vec<*const RefCell<Vec<Value>>>) {
    match v {
        Value::Int(i) => out.push_str(&i.to_string()),
        Value::Arr(r) => {
            let p = Rc::as_ptr(r);
            if stack.contains(&p) { out.push_str("[...]"); return; }
            stack.push(p);
            out.push('[');
            let b = r.borrow();
            for (k, e) in b.iter().enumerate() {
                if k > 0 { out.push_str(", "); }
                fmt(e, out, stack);
            }
            out.push(']');
            stack.pop();
        }
    }
}

impl Interp {
    fn eval(&mut self, e: &Expr, env: &mut Env) -> Result<Value, RtErr> {
        match e {
            Expr::Int(v) => Ok(Value::Int(*v)),
            Expr::Var(n, l) => match env.vars.iter().rposition(|(x, _)| x == n) {
                Some(p) => Ok(env.vars[p].1.clone()),
                None => re(*l, "undefined variable"),
            },
            Expr::Call(n, args, l) => {
                let f = match self.funcs[*n].clone() { Some(f) => f, None => return re(*l, "undefined function") };
                if f.params.len() != args.len() { return re(*l, "wrong argument count"); }
                let mut vals = Vec::with_capacity(args.len());
                for a in args { vals.push(self.eval(a, env)?); }
                if self.depth >= 1000 { return re(*l, "stack overflow"); }
                let mut ne = Env { vars: f.params.iter().cloned().zip(vals.into_iter()).collect() };
                self.depth += 1;
                let mut result = Value::Int(0);
                for s in &f.body {
                    match self.exec(s, &mut ne)? {
                        Flow::Ret(v) => { result = v; break; }
                        _ => {}
                    }
                }
                self.depth -= 1;
                Ok(result)
            }
            Expr::ArrayNew(x, l) => match self.eval(x, env)? {
                Value::Int(k) => {
                    if k < 0 { return re(*l, "negative size"); }
                    Ok(Value::Arr(Rc::new(RefCell::new(vec![Value::Int(0); k as usize]))))
                }
                _ => re(*l, "type error"),
            },
            Expr::Len(x, l) => match self.eval(x, env)? {
                Value::Arr(r) => Ok(Value::Int(r.borrow().len() as i64)),
                _ => re(*l, "type error"),
            },
            Expr::List(xs) => {
                let mut v = Vec::with_capacity(xs.len());
                for x in xs { v.push(self.eval(x, env)?); }
                Ok(Value::Arr(Rc::new(RefCell::new(v))))
            }
            Expr::Index(a, i, l) => {
                let av = self.eval(a, env)?;
                let iv = self.eval(i, env)?;
                index(&av, &iv, *l)
            }
            Expr::Neg(x, l) => match self.eval(x, env)? {
                Value::Int(k) => match k.checked_neg() { Some(r) => Ok(Value::Int(r)), None => re(*l, "overflow") },
                _ => re(*l, "type error"),
            },
            Expr::Not(x, l) => match self.eval(x, env)? {
                Value::Int(k) => Ok(Value::Int((k == 0) as i64)),
                _ => re(*l, "type error"),
            },
            Expr::Bin(op, a, b, l) => {
                let l = *l;
                if *op == Op::And || *op == Op::Or {
                    let av = match self.eval(a, env)? { Value::Int(k) => k, _ => return re(l, "type error") };
                    if *op == Op::And && av == 0 { return Ok(Value::Int(0)); }
                    if *op == Op::Or && av != 0 { return Ok(Value::Int(1)); }
                    let bv = match self.eval(b, env)? { Value::Int(k) => k, _ => return re(l, "type error") };
                    return Ok(Value::Int((bv != 0) as i64));
                }
                let av = self.eval(a, env)?;
                let bv = self.eval(b, env)?;
                if *op == Op::Eq || *op == Op::Ne {
                    let eq = match (&av, &bv) {
                        (Value::Int(x), Value::Int(y)) => x == y,
                        (Value::Arr(x), Value::Arr(y)) => Rc::ptr_eq(x, y),
                        _ => return re(l, "type error"),
                    };
                    return Ok(Value::Int(if *op == Op::Eq { eq as i64 } else { (!eq) as i64 }));
                }
                let (x, y) = match (av, bv) { (Value::Int(x), Value::Int(y)) => (x, y), _ => return re(l, "type error") };
                let r = match op {
                    Op::Add => x.checked_add(y),
                    Op::Sub => x.checked_sub(y),
                    Op::Mul => x.checked_mul(y),
                    Op::Div => { if y == 0 { return re(l, "division by zero"); } x.checked_div(y) }
                    Op::Mod => { if y == 0 { return re(l, "division by zero"); } Some(x.wrapping_rem(y)) }
                    Op::Lt => Some((x < y) as i64),
                    Op::Le => Some((x <= y) as i64),
                    Op::Gt => Some((x > y) as i64),
                    Op::Ge => Some((x >= y) as i64),
                    _ => unreachable!(),
                };
                match r { Some(v) => Ok(Value::Int(v)), None => re(l, "overflow") }
            }
        }
    }

    fn exec_block(&mut self, b: &[Stmt], env: &mut Env) -> Result<Flow, RtErr> {
        let m = env.vars.len();
        for s in b {
            let f = self.exec(s, env)?;
            if !matches!(f, Flow::Normal) { env.vars.truncate(m); return Ok(f); }
        }
        env.vars.truncate(m);
        Ok(Flow::Normal)
    }

    fn cond(&mut self, c: &Expr, line: usize, env: &mut Env) -> Result<bool, RtErr> {
        match self.eval(c, env)? { Value::Int(k) => Ok(k != 0), _ => re(line, "type error") }
    }

    fn exec(&mut self, s: &Stmt, env: &mut Env) -> Result<Flow, RtErr> {
        match s {
            Stmt::Let(n, e) => { let v = self.eval(e, env)?; env.vars.push((*n, v)); }
            Stmt::Assign(n, l, idx, e) => {
                let pos = match env.vars.iter().rposition(|(x, _)| x == n) { Some(p) => p, None => return re(*l, "undefined variable") };
                if idx.is_empty() {
                    let v = self.eval(e, env)?;
                    env.vars[pos].1 = v;
                } else {
                    let mut cur = env.vars[pos].1.clone();
                    let k = idx.len();
                    for (ie, il) in &idx[..k - 1] {
                        let iv = self.eval(ie, env)?;
                        cur = index(&cur, &iv, *il)?;
                    }
                    let (le, ll) = &idx[k - 1];
                    let iv = self.eval(le, env)?;
                    let v = self.eval(e, env)?;
                    match (&cur, &iv) {
                        (Value::Arr(r), Value::Int(i)) => {
                            let mut b = r.borrow_mut();
                            if *i < 0 || (*i as u64) >= b.len() as u64 { return re(*ll, "index out of range"); }
                            b[*i as usize] = v;
                        }
                        _ => return re(*ll, "type error"),
                    }
                }
            }
            Stmt::Expr(e) => { self.eval(e, env)?; }
            Stmt::Print(e) => {
                let v = self.eval(e, env)?;
                let mut st = vec![];
                fmt(&v, &mut self.out, &mut st);
                self.out.push('\n');
            }
            Stmt::If(c, l, th, els) => {
                if self.cond(c, *l, env)? { return self.exec_block(th, env); }
                else if let Some(b) = els { return self.exec_block(b, env); }
            }
            Stmt::While(c, l, b) => {
                loop {
                    if !self.cond(c, *l, env)? { break; }
                    match self.exec_block(b, env)? {
                        Flow::Break => break,
                        Flow::Ret(v) => return Ok(Flow::Ret(v)),
                        _ => {}
                    }
                }
            }
            Stmt::Break => return Ok(Flow::Break),
            Stmt::Continue => return Ok(Flow::Continue),
            Stmt::Return(e) => {
                let v = match e { Some(e) => self.eval(e, env)?, None => Value::Int(0) };
                return Ok(Flow::Ret(v));
            }
            Stmt::Block(b) => return self.exec_block(b, env),
        }
        Ok(Flow::Normal)
    }
}

fn run() {
    let mut src = Vec::new();
    io::stdin().read_to_end(&mut src).unwrap();
    let mut names = HashMap::new();
    let toks = lex(&src, &mut names);
    let mut p = Parser { toks: &toks, pos: 0, loop_depth: 0, in_fn: false, lets: vec![], fnames: HashSet::new(), funcs: vec![] };
    let prog = match p.program() {
        Ok(v) => v,
        Err(line) => { println!("SYNTAX ERROR line {}", line); return; }
    };
    let mut funcs: Vec<Option<Rc<Func>>> = vec![None; names.len()];
    for (n, f) in p.funcs.drain(..) { funcs[n] = Some(f); }
    let mut it = Interp { funcs, out: String::new(), depth: 0 };
    let mut env = Env { vars: vec![] };
    let mut errline = None;
    for s in &prog {
        match it.exec(s, &mut env) {
            Ok(_) => {}
            Err(e) => { errline = Some(e); break; }
        }
    }
    let mut out = std::mem::take(&mut it.out);
    if let Some(e) = errline { out.push_str(&format!("RUNTIME ERROR line {}: {}\n", e.line, e.kind)); }
    let so = io::stdout();
    let mut lk = so.lock();
    lk.write_all(out.as_bytes()).unwrap();
    lk.flush().unwrap();
}

fn main() {
    let h = std::thread::Builder::new().stack_size(1 << 30).spawn(run).unwrap();
    h.join().unwrap();
}
```