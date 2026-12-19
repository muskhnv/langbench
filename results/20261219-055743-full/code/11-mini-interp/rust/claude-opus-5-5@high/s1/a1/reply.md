The program works in three stages:

1. **Lexer.** It always takes the longest token. An over-long integer, a lone `&` or `|`, or any unknown character becomes an `Invalid` token, and lexing stops there. The parser always fails at or before that token anyway.
2. **Parser.** It is recursive descent and reports the first token that cannot continue a valid program. Each choice is made by looking at the next token, so that first failing token is exactly the error token the spec defines. If the input runs out first, the error is on the line of the last token.
   - **Assignments** are parsed as an expression. When `=` follows, the expression is accepted as a target only if it is a bare identifier followed by `[...]` indexes; otherwise the error is the `=`.
   - **Static rules** are checked at the token that breaks them. This covers `break`/`continue` outside a loop, `return` outside a function, and duplicate function names, parameters, or `let`s in the same block.
3. **Interpreter.** It walks the syntax tree. Arrays are shared references (`Rc<RefCell<…>>`), and each function call gets its own list of scopes, so a function never sees the caller's variables. All arithmetic is checked for overflow, and errors report the line of the token they belong to.
   - Printing keeps a stack of the arrays currently being printed, so a cycle prints as `[...]`.
   - The interpreter runs on a thread with a large stack so that 1000 nested calls are safe.

```rust
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};
use std::rc::Rc;

#[derive(Clone, PartialEq, Debug)]
enum Tok { Int(i64), Ident(String), Sym(&'static str), Invalid }
struct Token { t: Tok, line: usize }

const KW: [&str; 11] = ["fn","let","if","else","while","break","continue","return","print","array","len"];
const OPS2: [&str; 6] = ["==","!=","<=",">=","&&","||"];
const OPS1: [&str; 17] = ["+","-","*","/","%","<",">","!","=","(",")","[","]","{","}",",",";"];

fn lex(s: &[u8]) -> Vec<Token> {
    let mut v = Vec::new();
    let mut i = 0; let mut line = 1;
    while i < s.len() {
        let c = s[i];
        if c == b'\n' { line += 1; i += 1; continue; }
        if c == b' ' || c == b'\t' || c == b'\r' { i += 1; continue; }
        if c == b'#' { while i < s.len() && s[i] != b'\n' { i += 1; } continue; }
        if c.is_ascii_digit() {
            let mut val: Option<i64> = Some(0);
            while i < s.len() && s[i].is_ascii_digit() {
                let d = (s[i] - b'0') as i64;
                val = val.and_then(|x| x.checked_mul(10)).and_then(|x| x.checked_add(d));
                i += 1;
            }
            match val { Some(x) => v.push(Token { t: Tok::Int(x), line }), None => { v.push(Token { t: Tok::Invalid, line }); return v; } }
            continue;
        }
        if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < s.len() && (s[i].is_ascii_alphanumeric() || s[i] == b'_') { i += 1; }
            let w = std::str::from_utf8(&s[st..i]).unwrap();
            let mut t = Tok::Ident(w.to_string());
            for k in KW.iter() { if *k == w { t = Tok::Sym(k); } }
            v.push(Token { t, line });
            continue;
        }
        if i + 1 < s.len() {
            let two = &s[i..i + 2];
            if let Some(op) = OPS2.iter().find(|o| o.as_bytes() == two) {
                v.push(Token { t: Tok::Sym(op), line }); i += 2; continue;
            }
        }
        if let Some(op) = OPS1.iter().find(|o| o.as_bytes()[0] == c) {
            v.push(Token { t: Tok::Sym(op), line }); i += 1; continue;
        }
        v.push(Token { t: Tok::Invalid, line });
        return v;
    }
    v
}

#[derive(Clone, Copy, PartialEq)]
enum BinOp { Add, Sub, Mul, Div, Mod, Lt, Le, Gt, Ge, Eq, Ne, And, Or }

enum Expr {
    Int(i64),
    Var(usize, usize),
    Call(usize, Vec<Expr>, usize),
    ArrayNew(Box<Expr>, usize),
    Len(Box<Expr>, usize),
    ArrayLit(Vec<Expr>),
    Index(Box<Expr>, Box<Expr>, usize),
    Neg(Box<Expr>, usize),
    Not(Box<Expr>, usize),
    Bin(BinOp, Box<Expr>, Box<Expr>, usize),
}

enum Else { Block(Vec<Stmt>), If(Box<Stmt>) }

enum Stmt {
    Let(usize, Expr),
    Assign(usize, usize, Vec<(Expr, usize)>, Expr),
    ExprS(Expr),
    Print(Expr),
    If(Expr, usize, Vec<Stmt>, Option<Else>),
    While(Expr, usize, Vec<Stmt>),
    Break, Continue,
    Return(Option<Expr>),
    Block(Vec<Stmt>),
}

struct Func { params: Vec<usize>, body: Vec<Stmt> }

type PResult<T> = Result<T, usize>;

struct Parser<'a> {
    toks: &'a [Token], pos: usize,
    names: HashMap<String, usize>,
    funcs: Vec<(usize, Func)>,
    func_names: HashSet<String>,
    loop_depth: usize, in_func: bool,
    scopes: Vec<HashSet<String>>,
}

impl<'a> Parser<'a> {
    fn intern(&mut self, s: &str) -> usize {
        if let Some(&i) = self.names.get(s) { return i; }
        let n = self.names.len(); self.names.insert(s.to_string(), n); n
    }
    fn cur_line(&self) -> usize {
        if self.pos < self.toks.len() { self.toks[self.pos].line } else { self.toks.last().map(|t| t.line).unwrap_or(0) }
    }
    fn fail<T>(&self) -> PResult<T> { Err(self.cur_line()) }
    fn peek_sym(&self, s: &str) -> bool {
        matches!(self.toks.get(self.pos), Some(Token { t: Tok::Sym(x), .. }) if *x == s)
    }
    fn peek_op(&self, ops: &[&'static str]) -> Option<&'static str> {
        if let Some(Token { t: Tok::Sym(x), .. }) = self.toks.get(self.pos) {
            for o in ops { if *o == *x { return Some(o); } }
        }
        None
    }
    fn expect(&mut self, s: &str) -> PResult<usize> {
        if self.peek_sym(s) { let l = self.cur_line(); self.pos += 1; Ok(l) } else { self.fail() }
    }
    fn expect_ident(&mut self) -> PResult<(String, usize)> {
        if let Some(Token { t: Tok::Ident(s), line }) = self.toks.get(self.pos) {
            self.pos += 1; Ok((s.clone(), *line))
        } else { self.fail() }
    }
    fn program(&mut self) -> PResult<Vec<Stmt>> {
        self.scopes.push(HashSet::new());
        let mut stmts = vec![];
        while self.pos < self.toks.len() {
            if self.peek_sym("fn") { self.funcdef()?; } else { stmts.push(self.statement()?); }
        }
        Ok(stmts)
    }
    fn funcdef(&mut self) -> PResult<()> {
        self.pos += 1;
        let (name, line) = self.expect_ident()?;
        if self.func_names.contains(&name) { return Err(line); }
        self.func_names.insert(name.clone());
        let fid = self.intern(&name);
        self.expect("(")?;
        let mut params = vec![]; let mut set = HashSet::new();
        if !self.peek_sym(")") {
            loop {
                let (p, pl) = self.expect_ident()?;
                if !set.insert(p.clone()) { return Err(pl); }
                params.push(self.intern(&p));
                if self.peek_sym(",") { self.pos += 1; } else { break; }
            }
        }
        self.expect(")")?;
        let saved = (self.in_func, self.loop_depth);
        self.in_func = true; self.loop_depth = 0;
        let body = self.block_with(set)?;
        self.in_func = saved.0; self.loop_depth = saved.1;
        self.funcs.push((fid, Func { params, body }));
        Ok(())
    }
    fn block(&mut self) -> PResult<Vec<Stmt>> { self.block_with(HashSet::new()) }
    fn block_with(&mut self, set: HashSet<String>) -> PResult<Vec<Stmt>> {
        self.expect("{")?;
        self.scopes.push(set);
        let mut v = vec![];
        loop {
            if self.peek_sym("}") { self.pos += 1; break; }
            if self.pos >= self.toks.len() { return self.fail(); }
            v.push(self.statement()?);
        }
        self.scopes.pop();
        Ok(v)
    }
    fn ifstmt(&mut self) -> PResult<Stmt> {
        let line = self.cur_line(); self.pos += 1;
        self.expect("(")?; let c = self.expr()?; self.expect(")")?;
        let then = self.block()?;
        let els = if self.peek_sym("else") {
            self.pos += 1;
            if self.peek_sym("{") { Some(Else::Block(self.block()?)) }
            else if self.peek_sym("if") { Some(Else::If(Box::new(self.ifstmt()?))) }
            else { return self.fail(); }
        } else { None };
        Ok(Stmt::If(c, line, then, els))
    }
    fn statement(&mut self) -> PResult<Stmt> {
        let toks = self.toks;
        let line = self.cur_line();
        match toks.get(self.pos).map(|t| &t.t) {
            Some(Tok::Sym("let")) => {
                self.pos += 1;
                let (name, nl) = self.expect_ident()?;
                if !self.scopes.last_mut().unwrap().insert(name.clone()) { return Err(nl); }
                self.expect("=")?;
                let e = self.expr()?; self.expect(";")?;
                let id = self.intern(&name);
                Ok(Stmt::Let(id, e))
            }
            Some(Tok::Sym("print")) => {
                self.pos += 1; let e = self.expr()?; self.expect(";")?; Ok(Stmt::Print(e))
            }
            Some(Tok::Sym("if")) => self.ifstmt(),
            Some(Tok::Sym("while")) => {
                self.pos += 1;
                self.expect("(")?; let c = self.expr()?; self.expect(")")?;
                self.loop_depth += 1;
                let b = self.block();
                self.loop_depth -= 1;
                Ok(Stmt::While(c, line, b?))
            }
            Some(Tok::Sym("break")) => {
                if self.loop_depth == 0 { return Err(line); }
                self.pos += 1; self.expect(";")?; Ok(Stmt::Break)
            }
            Some(Tok::Sym("continue")) => {
                if self.loop_depth == 0 { return Err(line); }
                self.pos += 1; self.expect(";")?; Ok(Stmt::Continue)
            }
            Some(Tok::Sym("return")) => {
                if !self.in_func { return Err(line); }
                self.pos += 1;
                let e = if self.peek_sym(";") { None } else { Some(self.expr()?) };
                self.expect(";")?;
                Ok(Stmt::Return(e))
            }
            Some(Tok::Sym("{")) => Ok(Stmt::Block(self.block()?)),
            _ => {
                let start = self.pos;
                let e = self.expr()?;
                if self.peek_sym("=") {
                    let eq_line = self.cur_line();
                    let first_ident = matches!(toks.get(start).map(|t| &t.t), Some(Tok::Ident(_)));
                    let mut idx = vec![];
                    let mut cur = e;
                    let base = loop {
                        match cur {
                            Expr::Index(a, i, l) => { idx.push((*i, l)); cur = *a; }
                            Expr::Var(id, l) => break Some((id, l)),
                            _ => break None,
                        }
                    };
                    if !first_ident || base.is_none() { return Err(eq_line); }
                    let (id, l) = base.unwrap();
                    idx.reverse();
                    self.pos += 1;
                    let rhs = self.expr()?; self.expect(";")?;
                    Ok(Stmt::Assign(id, l, idx, rhs))
                } else {
                    self.expect(";")?;
                    Ok(Stmt::ExprS(e))
                }
            }
        }
    }
    fn expr(&mut self) -> PResult<Expr> {
        let mut l = self.and()?;
        while self.peek_sym("||") {
            let line = self.cur_line(); self.pos += 1;
            let r = self.and()?;
            l = Expr::Bin(BinOp::Or, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn and(&mut self) -> PResult<Expr> {
        let mut l = self.equality()?;
        while self.peek_sym("&&") {
            let line = self.cur_line(); self.pos += 1;
            let r = self.equality()?;
            l = Expr::Bin(BinOp::And, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn equality(&mut self) -> PResult<Expr> {
        let l = self.relation()?;
        if let Some(op) = self.peek_op(&["==", "!="]) {
            let line = self.cur_line(); self.pos += 1;
            let r = self.relation()?;
            let o = if op == "==" { BinOp::Eq } else { BinOp::Ne };
            return Ok(Expr::Bin(o, Box::new(l), Box::new(r), line));
        }
        Ok(l)
    }
    fn relation(&mut self) -> PResult<Expr> {
        let l = self.sum()?;
        if let Some(op) = self.peek_op(&["<", "<=", ">", ">="]) {
            let line = self.cur_line(); self.pos += 1;
            let r = self.sum()?;
            let o = match op { "<" => BinOp::Lt, "<=" => BinOp::Le, ">" => BinOp::Gt, _ => BinOp::Ge };
            return Ok(Expr::Bin(o, Box::new(l), Box::new(r), line));
        }
        Ok(l)
    }
    fn sum(&mut self) -> PResult<Expr> {
        let mut l = self.product()?;
        while let Some(op) = self.peek_op(&["+", "-"]) {
            let line = self.cur_line(); self.pos += 1;
            let r = self.product()?;
            let o = if op == "+" { BinOp::Add } else { BinOp::Sub };
            l = Expr::Bin(o, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn product(&mut self) -> PResult<Expr> {
        let mut l = self.unary()?;
        while let Some(op) = self.peek_op(&["*", "/", "%"]) {
            let line = self.cur_line(); self.pos += 1;
            let r = self.unary()?;
            let o = match op { "*" => BinOp::Mul, "/" => BinOp::Div, _ => BinOp::Mod };
            l = Expr::Bin(o, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }
    fn unary(&mut self) -> PResult<Expr> {
        if let Some(op) = self.peek_op(&["-", "!"]) {
            let line = self.cur_line(); self.pos += 1;
            let a = self.unary()?;
            return Ok(if op == "-" { Expr::Neg(Box::new(a), line) } else { Expr::Not(Box::new(a), line) });
        }
        self.postfix()
    }
    fn postfix(&mut self) -> PResult<Expr> {
        let mut e = self.primary()?;
        while self.peek_sym("[") {
            let line = self.cur_line(); self.pos += 1;
            let i = self.expr()?; self.expect("]")?;
            e = Expr::Index(Box::new(e), Box::new(i), line);
        }
        Ok(e)
    }
    fn args(&mut self, close: &str) -> PResult<Vec<Expr>> {
        let mut v = vec![];
        if self.peek_sym(close) { self.pos += 1; return Ok(v); }
        loop {
            v.push(self.expr()?);
            if self.peek_sym(",") { self.pos += 1; } else { self.expect(close)?; break; }
        }
        Ok(v)
    }
    fn primary(&mut self) -> PResult<Expr> {
        let toks = self.toks;
        let line = self.cur_line();
        match toks.get(self.pos).map(|t| &t.t) {
            Some(Tok::Int(v)) => { self.pos += 1; Ok(Expr::Int(*v)) }
            Some(Tok::Ident(s)) => {
                self.pos += 1;
                let id = self.intern(s);
                if self.peek_sym("(") {
                    self.pos += 1;
                    let a = self.args(")")?;
                    Ok(Expr::Call(id, a, line))
                } else { Ok(Expr::Var(id, line)) }
            }
            Some(Tok::Sym("array")) => {
                self.pos += 1; self.expect("(")?; let e = self.expr()?; self.expect(")")?;
                Ok(Expr::ArrayNew(Box::new(e), line))
            }
            Some(Tok::Sym("len")) => {
                self.pos += 1; self.expect("(")?; let e = self.expr()?; self.expect(")")?;
                Ok(Expr::Len(Box::new(e), line))
            }
            Some(Tok::Sym("(")) => {
                self.pos += 1; let e = self.expr()?; self.expect(")")?; Ok(e)
            }
            Some(Tok::Sym("[")) => {
                self.pos += 1; let a = self.args("]")?; Ok(Expr::ArrayLit(a))
            }
            _ => self.fail(),
        }
    }
}

#[derive(Clone)]
enum Value { Int(i64), Arr(Rc<RefCell<Vec<Value>>>) }
struct RtErr { line: usize, kind: &'static str }
type R<T> = Result<T, RtErr>;
enum Flow { Normal, Break, Continue, Return(Value) }
type Env = Vec<Vec<(usize, Value)>>;

fn err<T>(line: usize, kind: &'static str) -> R<T> { Err(RtErr { line, kind }) }

fn find(env: &Env, id: usize) -> Option<(usize, usize)> {
    for si in (0..env.len()).rev() {
        for vi in (0..env[si].len()).rev() {
            if env[si][vi].0 == id { return Some((si, vi)); }
        }
    }
    None
}

fn index_val(a: Value, i: Value, line: usize) -> R<Value> {
    match (a, i) {
        (Value::Arr(arr), Value::Int(i)) => {
            let b = arr.borrow();
            if i < 0 || i as u64 >= b.len() as u64 { return err(line, "index out of range"); }
            Ok(b[i as usize].clone())
        }
        _ => err(line, "type error"),
    }
}

fn fmt_val(v: &Value, out: &mut String, stack: &mut Vec<*const RefCell<Vec<Value>>>) {
    match v {
        Value::Int(x) => out.push_str(&x.to_string()),
        Value::Arr(a) => {
            stack.push(Rc::as_ptr(a));
            out.push('[');
            let b = a.borrow();
            for (k, e) in b.iter().enumerate() {
                if k > 0 { out.push_str(", "); }
                if let Value::Arr(ea) = e {
                    if stack.contains(&Rc::as_ptr(ea)) { out.push_str("[...]"); continue; }
                }
                fmt_val(e, out, stack);
            }
            out.push(']');
            stack.pop();
        }
    }
}

struct Interp { funcs: Vec<Option<Rc<Func>>>, depth: usize, out: String }

impl Interp {
    fn eval(&mut self, e: &Expr, env: &mut Env) -> R<Value> {
        match e {
            Expr::Int(v) => Ok(Value::Int(*v)),
            Expr::Var(id, line) => match find(env, *id) {
                Some((s, v)) => Ok(env[s][v].1.clone()),
                None => err(*line, "undefined variable"),
            },
            Expr::Call(id, args, line) => {
                let f = match &self.funcs[*id] { Some(f) => f.clone(), None => return err(*line, "undefined function") };
                if args.len() != f.params.len() { return err(*line, "wrong argument count"); }
                let mut vals = Vec::with_capacity(args.len());
                for a in args { vals.push(self.eval(a, env)?); }
                if self.depth >= 1000 { return err(*line, "stack overflow"); }
                self.depth += 1;
                let mut ne: Env = vec![f.params.iter().cloned().zip(vals).collect()];
                let r = self.exec_stmts(&f.body, &mut ne);
                self.depth -= 1;
                match r? { Flow::Return(v) => Ok(v), _ => Ok(Value::Int(0)) }
            }
            Expr::ArrayNew(a, line) => match self.eval(a, env)? {
                Value::Int(n) => {
                    if n < 0 { return err(*line, "negative size"); }
                    Ok(Value::Arr(Rc::new(RefCell::new(vec![Value::Int(0); n as usize]))))
                }
                _ => err(*line, "type error"),
            },
            Expr::Len(a, line) => match self.eval(a, env)? {
                Value::Arr(a) => Ok(Value::Int(a.borrow().len() as i64)),
                _ => err(*line, "type error"),
            },
            Expr::ArrayLit(es) => {
                let mut v = Vec::with_capacity(es.len());
                for x in es { v.push(self.eval(x, env)?); }
                Ok(Value::Arr(Rc::new(RefCell::new(v))))
            }
            Expr::Index(a, i, line) => {
                let va = self.eval(a, env)?;
                let vi = self.eval(i, env)?;
                index_val(va, vi, *line)
            }
            Expr::Neg(a, line) => match self.eval(a, env)? {
                Value::Int(x) => match x.checked_neg() { Some(y) => Ok(Value::Int(y)), None => err(*line, "overflow") },
                _ => err(*line, "type error"),
            },
            Expr::Not(a, line) => match self.eval(a, env)? {
                Value::Int(x) => Ok(Value::Int(if x == 0 { 1 } else { 0 })),
                _ => err(*line, "type error"),
            },
            Expr::Bin(op, a, b, line) => {
                let line = *line;
                if *op == BinOp::And || *op == BinOp::Or {
                    let x = match self.eval(a, env)? { Value::Int(x) => x, _ => return err(line, "type error") };
                    if *op == BinOp::And && x == 0 { return Ok(Value::Int(0)); }
                    if *op == BinOp::Or && x != 0 { return Ok(Value::Int(1)); }
                    let y = match self.eval(b, env)? { Value::Int(y) => y, _ => return err(line, "type error") };
                    return Ok(Value::Int(if y != 0 { 1 } else { 0 }));
                }
                let va = self.eval(a, env)?;
                let vb = self.eval(b, env)?;
                if *op == BinOp::Eq || *op == BinOp::Ne {
                    let eq = match (&va, &vb) {
                        (Value::Int(x), Value::Int(y)) => x == y,
                        (Value::Arr(x), Value::Arr(y)) => Rc::ptr_eq(x, y),
                        _ => return err(line, "type error"),
                    };
                    let r = if *op == BinOp::Eq { eq } else { !eq };
                    return Ok(Value::Int(r as i64));
                }
                let (x, y) = match (va, vb) { (Value::Int(x), Value::Int(y)) => (x, y), _ => return err(line, "type error") };
                let ov = |r: Option<i64>| -> R<Value> { match r { Some(v) => Ok(Value::Int(v)), None => err(line, "overflow") } };
                match op {
                    BinOp::Add => ov(x.checked_add(y)),
                    BinOp::Sub => ov(x.checked_sub(y)),
                    BinOp::Mul => ov(x.checked_mul(y)),
                    BinOp::Div => { if y == 0 { return err(line, "division by zero"); } ov(x.checked_div(y)) }
                    BinOp::Mod => { if y == 0 { return err(line, "division by zero"); } Ok(Value::Int(x.wrapping_rem(y))) }
                    BinOp::Lt => Ok(Value::Int((x < y) as i64)),
                    BinOp::Le => Ok(Value::Int((x <= y) as i64)),
                    BinOp::Gt => Ok(Value::Int((x > y) as i64)),
                    BinOp::Ge => Ok(Value::Int((x >= y) as i64)),
                    _ => unreachable!(),
                }
            }
        }
    }
    fn exec_block(&mut self, s: &[Stmt], env: &mut Env) -> R<Flow> {
        env.push(Vec::new());
        let r = self.exec_stmts(s, env);
        env.pop();
        r
    }
    fn exec_stmts(&mut self, s: &[Stmt], env: &mut Env) -> R<Flow> {
        for st in s {
            let f = self.exec_stmt(st, env)?;
            if !matches!(f, Flow::Normal) { return Ok(f); }
        }
        Ok(Flow::Normal)
    }
    fn exec_stmt(&mut self, s: &Stmt, env: &mut Env) -> R<Flow> {
        match s {
            Stmt::Let(id, e) => {
                let v = self.eval(e, env)?;
                env.last_mut().unwrap().push((*id, v));
            }
            Stmt::Assign(id, nl, idx, rhs) => {
                let (si, vi) = match find(env, *id) { Some(p) => p, None => return err(*nl, "undefined variable") };
                if idx.is_empty() {
                    let v = self.eval(rhs, env)?;
                    env[si][vi].1 = v;
                } else {
                    let mut cur = env[si][vi].1.clone();
                    let k = idx.len();
                    for (ie, l) in &idx[..k - 1] {
                        let iv = self.eval(ie, env)?;
                        cur = index_val(cur, iv, *l)?;
                    }
                    let (le, ll) = &idx[k - 1];
                    let iv = self.eval(le, env)?;
                    let v = self.eval(rhs, env)?;
                    match (cur, iv) {
                        (Value::Arr(a), Value::Int(i)) => {
                            let mut b = a.borrow_mut();
                            if i < 0 || i as u64 >= b.len() as u64 { return err(*ll, "index out of range"); }
                            b[i as usize] = v;
                        }
                        _ => return err(*ll, "type error"),
                    }
                }
            }
            Stmt::ExprS(e) => { self.eval(e, env)?; }
            Stmt::Print(e) => {
                let v = self.eval(e, env)?;
                let mut st = Vec::new();
                fmt_val(&v, &mut self.out, &mut st);
                self.out.push('\n');
            }
            Stmt::If(c, line, then, els) => {
                let x = match self.eval(c, env)? { Value::Int(x) => x, _ => return err(*line, "type error") };
                if x != 0 { return self.exec_block(then, env); }
                match els {
                    Some(Else::Block(b)) => return self.exec_block(b, env),
                    Some(Else::If(st)) => return self.exec_stmt(st, env),
                    None => {}
                }
            }
            Stmt::While(c, line, body) => {
                loop {
                    let x = match self.eval(c, env)? { Value::Int(x) => x, _ => return err(*line, "type error") };
                    if x == 0 { break; }
                    match self.exec_block(body, env)? {
                        Flow::Break => break,
                        Flow::Return(v) => return Ok(Flow::Return(v)),
                        _ => {}
                    }
                }
            }
            Stmt::Break => return Ok(Flow::Break),
            Stmt::Continue => return Ok(Flow::Continue),
            Stmt::Return(e) => {
                let v = match e { Some(e) => self.eval(e, env)?, None => Value::Int(0) };
                return Ok(Flow::Return(v));
            }
            Stmt::Block(b) => return self.exec_block(b, env),
        }
        Ok(Flow::Normal)
    }
}

fn run() {
    let mut src = Vec::new();
    std::io::stdin().read_to_end(&mut src).unwrap();
    let toks = lex(&src);
    let mut p = Parser {
        toks: &toks, pos: 0, names: HashMap::new(), funcs: vec![], func_names: HashSet::new(),
        loop_depth: 0, in_func: false, scopes: vec![],
    };
    let prog = match p.program() {
        Ok(s) => s,
        Err(line) => { println!("SYNTAX ERROR line {}", line); return; }
    };
    let n = p.names.len();
    let mut funcs: Vec<Option<Rc<Func>>> = (0..n).map(|_| None).collect();
    for (id, f) in p.funcs.drain(..) { funcs[id] = Some(Rc::new(f)); }
    let mut it = Interp { funcs, depth: 0, out: String::new() };
    let mut env: Env = vec![Vec::new()];
    let r = it.exec_stmts(&prog, &mut env);
    if let Err(e) = r {
        it.out.push_str(&format!("RUNTIME ERROR line {}: {}\n", e.line, e.kind));
    }
    let so = std::io::stdout();
    let mut l = so.lock();
    l.write_all(it.out.as_bytes()).unwrap();
    l.flush().unwrap();
}

fn main() {
    let h = std::thread::Builder::new().stack_size(1 << 29).spawn(run).unwrap();
    h.join().unwrap();
}
```