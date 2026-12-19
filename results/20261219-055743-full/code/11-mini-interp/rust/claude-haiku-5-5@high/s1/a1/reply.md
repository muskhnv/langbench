```rust
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};
use std::rc::Rc;

#[derive(Clone, Debug, PartialEq)]
enum Tk {
    Int(i64),
    Id(String),
    Kw(&'static str),
    Sym(&'static str),
    Bad,
}

#[derive(Clone, Debug)]
struct Tok {
    k: Tk,
    line: usize,
}

const KEYWORDS: &[&str] = &[
    "fn", "let", "if", "else", "while", "break", "continue", "return", "print", "array", "len",
];
const SYM2: &[&str] = &["==", "!=", "<=", ">=", "&&", "||"];
const SYM1: &[&str] = &[
    "+", "-", "*", "/", "%", "<", ">", "!", "=", "(", ")", "[", "]", "{", "}", ",", ";",
];

fn lex(src: &[u8]) -> Vec<Tok> {
    let n = src.len();
    let mut i = 0usize;
    let mut line = 1usize;
    let mut out = Vec::new();
    while i < n {
        let c = src[i];
        if c == b'\n' {
            line += 1;
            i += 1;
        } else if c == b' ' || c == b'\t' || c == b'\r' {
            i += 1;
        } else if c == b'#' {
            while i < n && src[i] != b'\n' {
                i += 1;
            }
        } else if c.is_ascii_digit() {
            let st = i;
            while i < n && src[i].is_ascii_digit() {
                i += 1;
            }
            let mut v: i64 = 0;
            let mut bad = false;
            for &d in &src[st..i] {
                match v.checked_mul(10).and_then(|x| x.checked_add((d - b'0') as i64)) {
                    Some(x) => v = x,
                    None => {
                        bad = true;
                        break;
                    }
                }
            }
            out.push(Tok {
                k: if bad { Tk::Bad } else { Tk::Int(v) },
                line,
            });
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let st = i;
            while i < n && (src[i].is_ascii_alphanumeric() || src[i] == b'_') {
                i += 1;
            }
            let w = String::from_utf8_lossy(&src[st..i]).into_owned();
            let k = match KEYWORDS.iter().copied().find(|k| *k == w.as_str()) {
                Some(k) => Tk::Kw(k),
                None => Tk::Id(w),
            };
            out.push(Tok { k, line });
        } else {
            let mut found: Option<&'static str> = None;
            if i + 2 <= n {
                let two = &src[i..i + 2];
                found = SYM2.iter().copied().find(|s| s.as_bytes() == two);
            }
            if found.is_none() {
                let one = &src[i..i + 1];
                found = SYM1.iter().copied().find(|s| s.as_bytes() == one);
            }
            match found {
                Some(s) => {
                    out.push(Tok { k: Tk::Sym(s), line });
                    i += s.len();
                }
                None => {
                    out.push(Tok { k: Tk::Bad, line });
                    i += 1;
                }
            }
        }
    }
    out
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum BinOp {
    Add,
    Sub,
    Mul,
    Div,
    Mod,
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
}

enum Expr {
    Int(i64),
    Var(String, usize),
    Group(Box<Expr>),
    Index(Box<Expr>, Box<Expr>, usize),
    Call(String, Vec<Expr>, usize),
    ArrayLit(Vec<Expr>),
    NewArr(Box<Expr>, usize),
    Len(Box<Expr>, usize),
    Neg(Box<Expr>, usize),
    Not(Box<Expr>, usize),
    Bin(BinOp, Box<Expr>, Box<Expr>, usize),
    And(Box<Expr>, Box<Expr>, usize),
    Or(Box<Expr>, Box<Expr>, usize),
}

type Block = Vec<Stmt>;

enum Stmt {
    Let(String, Expr),
    Assign(String, usize, Vec<(Expr, usize)>, Expr),
    ExprS(Expr),
    Print(Expr),
    If(Expr, usize, Block, Option<Block>),
    While(Expr, usize, Block),
    Break,
    Continue,
    Return(Option<Expr>),
    Block(Block),
}

struct FuncDef {
    name: String,
    params: Vec<String>,
    body: Block,
}

struct Parser {
    toks: Vec<Tok>,
    pos: usize,
    scopes: Vec<HashSet<String>>,
    fnames: HashSet<String>,
    loop_depth: usize,
    in_func: bool,
}

type PR<T> = Result<T, usize>;

fn into_target(e: Expr) -> Result<(String, usize, Vec<(Expr, usize)>), ()> {
    match e {
        Expr::Var(n, l) => Ok((n, l, Vec::new())),
        Expr::Index(b, i, l) => {
            let (n, nl, mut v) = into_target(*b)?;
            v.push((*i, l));
            Ok((n, nl, v))
        }
        _ => Err(()),
    }
}

impl Parser {
    fn cur_line(&self) -> usize {
        if self.pos < self.toks.len() {
            self.toks[self.pos].line
        } else {
            self.toks.last().map_or(1, |t| t.line)
        }
    }
    fn peek(&self) -> Option<&Tk> {
        self.toks.get(self.pos).map(|t| &t.k)
    }
    fn is_sym(&self, s: &str) -> bool {
        matches!(self.peek(), Some(Tk::Sym(x)) if *x == s)
    }
    fn is_kw(&self, s: &str) -> bool {
        matches!(self.peek(), Some(Tk::Kw(x)) if *x == s)
    }
    fn fail<T>(&self) -> PR<T> {
        Err(self.cur_line())
    }
    fn expect_sym(&mut self, s: &str) -> PR<()> {
        if self.is_sym(s) {
            self.pos += 1;
            Ok(())
        } else {
            self.fail()
        }
    }
    fn ident(&mut self) -> PR<(String, usize)> {
        let line = self.cur_line();
        let name = match self.peek() {
            Some(Tk::Id(n)) => n.clone(),
            _ => return self.fail(),
        };
        self.pos += 1;
        Ok((name, line))
    }

    fn program(&mut self) -> PR<(Vec<FuncDef>, Block)> {
        self.scopes.push(HashSet::new());
        let mut funcs = Vec::new();
        let mut top = Vec::new();
        while self.pos < self.toks.len() {
            if self.is_kw("fn") {
                funcs.push(self.funcdef()?);
            } else {
                top.push(self.statement()?);
            }
        }
        Ok((funcs, top))
    }

    fn funcdef(&mut self) -> PR<FuncDef> {
        self.pos += 1;
        let (name, nl) = self.ident()?;
        if !self.fnames.insert(name.clone()) {
            return Err(nl);
        }
        self.expect_sym("(")?;
        let mut params = Vec::new();
        let mut pset = HashSet::new();
        if !self.is_sym(")") {
            loop {
                let (p, pl) = self.ident()?;
                if !pset.insert(p.clone()) {
                    return Err(pl);
                }
                params.push(p);
                if self.is_sym(",") {
                    self.pos += 1;
                } else {
                    break;
                }
            }
        }
        self.expect_sym(")")?;
        self.loop_depth = 0;
        self.in_func = true;
        let body = self.block(pset)?;
        self.in_func = false;
        Ok(FuncDef { name, params, body })
    }

    fn block(&mut self, pre: HashSet<String>) -> PR<Block> {
        self.expect_sym("{")?;
        self.scopes.push(pre);
        let mut stmts = Vec::new();
        while !self.is_sym("}") {
            stmts.push(self.statement()?);
        }
        self.pos += 1;
        self.scopes.pop();
        Ok(stmts)
    }

    fn if_stmt(&mut self) -> PR<Stmt> {
        let line = self.cur_line();
        self.pos += 1;
        self.expect_sym("(")?;
        let c = self.expr()?;
        self.expect_sym(")")?;
        let then = self.block(HashSet::new())?;
        let els = if self.is_kw("else") {
            self.pos += 1;
            if self.is_kw("if") {
                let s = self.if_stmt()?;
                Some(vec![s])
            } else {
                Some(self.block(HashSet::new())?)
            }
        } else {
            None
        };
        Ok(Stmt::If(c, line, then, els))
    }

    fn statement(&mut self) -> PR<Stmt> {
        let line = self.cur_line();
        let kw: &'static str = match self.peek() {
            Some(Tk::Kw(k)) => *k,
            _ => "",
        };
        match kw {
            "let" => {
                self.pos += 1;
                let (name, nl) = self.ident()?;
                if self.scopes.last().unwrap().contains(&name) {
                    return Err(nl);
                }
                self.scopes.last_mut().unwrap().insert(name.clone());
                self.expect_sym("=")?;
                let e = self.expr()?;
                self.expect_sym(";")?;
                Ok(Stmt::Let(name, e))
            }
            "print" => {
                self.pos += 1;
                let e = self.expr()?;
                self.expect_sym(";")?;
                Ok(Stmt::Print(e))
            }
            "if" => self.if_stmt(),
            "while" => {
                self.pos += 1;
                self.expect_sym("(")?;
                let c = self.expr()?;
                self.expect_sym(")")?;
                self.loop_depth += 1;
                let body = self.block(HashSet::new())?;
                self.loop_depth -= 1;
                Ok(Stmt::While(c, line, body))
            }
            "break" => {
                if self.loop_depth == 0 {
                    return Err(line);
                }
                self.pos += 1;
                self.expect_sym(";")?;
                Ok(Stmt::Break)
            }
            "continue" => {
                if self.loop_depth == 0 {
                    return Err(line);
                }
                self.pos += 1;
                self.expect_sym(";")?;
                Ok(Stmt::Continue)
            }
            "return" => {
                if !self.in_func {
                    return Err(line);
                }
                self.pos += 1;
                let e = if self.is_sym(";") {
                    None
                } else {
                    Some(self.expr()?)
                };
                self.expect_sym(";")?;
                Ok(Stmt::Return(e))
            }
            _ => {
                if self.is_sym("{") {
                    let b = self.block(HashSet::new())?;
                    return Ok(Stmt::Block(b));
                }
                let e = self.expr()?;
                if self.is_sym("=") {
                    let (name, nl, idxs) = match into_target(e) {
                        Ok(t) => t,
                        Err(()) => return self.fail(),
                    };
                    self.pos += 1;
                    let rhs = self.expr()?;
                    self.expect_sym(";")?;
                    Ok(Stmt::Assign(name, nl, idxs, rhs))
                } else {
                    self.expect_sym(";")?;
                    Ok(Stmt::ExprS(e))
                }
            }
        }
    }

    fn expr(&mut self) -> PR<Expr> {
        let mut l = self.and_expr()?;
        while self.is_sym("||") {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.and_expr()?;
            l = Expr::Or(Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn and_expr(&mut self) -> PR<Expr> {
        let mut l = self.equality()?;
        while self.is_sym("&&") {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.equality()?;
            l = Expr::And(Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn equality(&mut self) -> PR<Expr> {
        let l = self.relation()?;
        let op = if self.is_sym("==") {
            BinOp::Eq
        } else if self.is_sym("!=") {
            BinOp::Ne
        } else {
            return Ok(l);
        };
        let line = self.cur_line();
        self.pos += 1;
        let r = self.relation()?;
        Ok(Expr::Bin(op, Box::new(l), Box::new(r), line))
    }

    fn relation(&mut self) -> PR<Expr> {
        let l = self.sum()?;
        let op = if self.is_sym("<") {
            BinOp::Lt
        } else if self.is_sym("<=") {
            BinOp::Le
        } else if self.is_sym(">") {
            BinOp::Gt
        } else if self.is_sym(">=") {
            BinOp::Ge
        } else {
            return Ok(l);
        };
        let line = self.cur_line();
        self.pos += 1;
        let r = self.sum()?;
        Ok(Expr::Bin(op, Box::new(l), Box::new(r), line))
    }

    fn sum(&mut self) -> PR<Expr> {
        let mut l = self.product()?;
        loop {
            let op = if self.is_sym("+") {
                BinOp::Add
            } else if self.is_sym("-") {
                BinOp::Sub
            } else {
                break;
            };
            let line = self.cur_line();
            self.pos += 1;
            let r = self.product()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn product(&mut self) -> PR<Expr> {
        let mut l = self.unary()?;
        loop {
            let op = if self.is_sym("*") {
                BinOp::Mul
            } else if self.is_sym("/") {
                BinOp::Div
            } else if self.is_sym("%") {
                BinOp::Mod
            } else {
                break;
            };
            let line = self.cur_line();
            self.pos += 1;
            let r = self.unary()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn unary(&mut self) -> PR<Expr> {
        let line = self.cur_line();
        if self.is_sym("-") {
            self.pos += 1;
            let e = self.unary()?;
            return Ok(Expr::Neg(Box::new(e), line));
        }
        if self.is_sym("!") {
            self.pos += 1;
            let e = self.unary()?;
            return Ok(Expr::Not(Box::new(e), line));
        }
        self.postfix()
    }

    fn postfix(&mut self) -> PR<Expr> {
        let mut e = self.primary()?;
        while self.is_sym("[") {
            let line = self.cur_line();
            self.pos += 1;
            let i = self.expr()?;
            self.expect_sym("]")?;
            e = Expr::Index(Box::new(e), Box::new(i), line);
        }
        Ok(e)
    }

    fn args(&mut self, close: &str) -> PR<Vec<Expr>> {
        let mut v = Vec::new();
        if self.is_sym(close) {
            self.pos += 1;
            return Ok(v);
        }
        loop {
            v.push(self.expr()?);
            if self.is_sym(",") {
                self.pos += 1;
            } else {
                break;
            }
        }
        self.expect_sym(close)?;
        Ok(v)
    }

    fn primary(&mut self) -> PR<Expr> {
        let line = self.cur_line();
        let tk = self.peek().cloned();
        match tk {
            Some(Tk::Int(n)) => {
                self.pos += 1;
                Ok(Expr::Int(n))
            }
            Some(Tk::Id(s)) => {
                self.pos += 1;
                if self.is_sym("(") {
                    self.pos += 1;
                    let a = self.args(")")?;
                    Ok(Expr::Call(s, a, line))
                } else {
                    Ok(Expr::Var(s, line))
                }
            }
            Some(Tk::Kw("array")) => {
                self.pos += 1;
                self.expect_sym("(")?;
                let e = self.expr()?;
                self.expect_sym(")")?;
                Ok(Expr::NewArr(Box::new(e), line))
            }
            Some(Tk::Kw("len")) => {
                self.pos += 1;
                self.expect_sym("(")?;
                let e = self.expr()?;
                self.expect_sym(")")?;
                Ok(Expr::Len(Box::new(e), line))
            }
            Some(Tk::Sym("(")) => {
                self.pos += 1;
                let e = self.expr()?;
                self.expect_sym(")")?;
                Ok(Expr::Group(Box::new(e)))
            }
            Some(Tk::Sym("[")) => {
                self.pos += 1;
                let v = self.args("]")?;
                Ok(Expr::ArrayLit(v))
            }
            _ => self.fail(),
        }
    }
}

struct RtErr {
    line: usize,
    kind: &'static str,
}
type RR<T> = Result<T, RtErr>;

fn rerr<T>(line: usize, kind: &'static str) -> RR<T> {
    Err(RtErr { line, kind })
}

#[derive(Clone)]
enum Val {
    Int(i64),
    Arr(Rc<RefCell<Vec<Val>>>),
}

enum Flow {
    Normal,
    Break,
    Continue,
    Return(Val),
}

fn as_int(v: &Val, line: usize) -> RR<i64> {
    match v {
        Val::Int(n) => Ok(*n),
        Val::Arr(_) => rerr(line, "type error"),
    }
}

fn index_get(cur: &Val, iv: &Val, line: usize) -> RR<Val> {
    let arr = match cur {
        Val::Arr(a) => a,
        _ => return rerr(line, "type error"),
    };
    let i = match iv {
        Val::Int(i) => *i,
        _ => return rerr(line, "type error"),
    };
    let b = arr.borrow();
    if i < 0 || i >= b.len() as i64 {
        return rerr(line, "index out of range");
    }
    Ok(b[i as usize].clone())
}

fn store_index(cur: &Val, iv: &Val, v: Val, line: usize) -> RR<()> {
    let arr = match cur {
        Val::Arr(a) => a,
        _ => return rerr(line, "type error"),
    };
    let i = match iv {
        Val::Int(i) => *i,
        _ => return rerr(line, "type error"),
    };
    let mut b = arr.borrow_mut();
    if i < 0 || i >= b.len() as i64 {
        return rerr(line, "index out of range");
    }
    b[i as usize] = v;
    Ok(())
}

fn binop(op: BinOp, a: &Val, b: &Val, line: usize) -> RR<Val> {
    if op == BinOp::Eq || op == BinOp::Ne {
        let eq = match (a, b) {
            (Val::Int(x), Val::Int(y)) => x == y,
            (Val::Arr(x), Val::Arr(y)) => Rc::ptr_eq(x, y),
            _ => return rerr(line, "type error"),
        };
        let r = if op == BinOp::Eq { eq } else { !eq };
        return Ok(Val::Int(r as i64));
    }
    let x = match a {
        Val::Int(x) => *x,
        _ => return rerr(line, "type error"),
    };
    let y = match b {
        Val::Int(y) => *y,
        _ => return rerr(line, "type error"),
    };
    let r: Option<i64> = match op {
        BinOp::Add => x.checked_add(y),
        BinOp::Sub => x.checked_sub(y),
        BinOp::Mul => x.checked_mul(y),
        BinOp::Div => {
            if y == 0 {
                return rerr(line, "division by zero");
            }
            x.checked_div(y)
        }
        BinOp::Mod => {
            if y == 0 {
                return rerr(line, "division by zero");
            }
            Some(x.checked_rem(y).unwrap_or(0))
        }
        BinOp::Lt => Some((x < y) as i64),
        BinOp::Le => Some((x <= y) as i64),
        BinOp::Gt => Some((x > y) as i64),
        BinOp::Ge => Some((x >= y) as i64),
        BinOp::Eq | BinOp::Ne => None,
    };
    match r {
        Some(v) => Ok(Val::Int(v)),
        None => rerr(line, "overflow"),
    }
}

fn fmt_val(v: &Val, stack: &mut Vec<*const RefCell<Vec<Val>>>, out: &mut String) {
    match v {
        Val::Int(n) => out.push_str(&n.to_string()),
        Val::Arr(a) => {
            stack.push(Rc::as_ptr(a));
            out.push('[');
            let b = a.borrow();
            for (k, e) in b.iter().enumerate() {
                if k > 0 {
                    out.push_str(", ");
                }
                match e {
                    Val::Int(_) => fmt_val(e, stack, out),
                    Val::Arr(c) => {
                        if stack.contains(&Rc::as_ptr(c)) {
                            out.push_str("[...]");
                        } else {
                            fmt_val(e, stack, out);
                        }
                    }
                }
            }
            out.push(']');
            stack.pop();
        }
    }
}

struct Interp {
    funcs: Vec<Rc<FuncDef>>,
    fmap: HashMap<String, usize>,
    vars: Vec<(String, Val)>,
    base: usize,
    depth: usize,
    out: String,
}

impl Interp {
    fn lookup(&self, name: &str) -> Option<usize> {
        (self.base..self.vars.len()).rev().find(|&i| self.vars[i].0 == name)
    }

    fn exec_block(&mut self, b: &[Stmt]) -> RR<Flow> {
        let mark = self.vars.len();
        let mut flow = Flow::Normal;
        for s in b {
            match self.exec(s)? {
                Flow::Normal => {}
                other => {
                    flow = other;
                    break;
                }
            }
        }
        self.vars.truncate(mark);
        Ok(flow)
    }

    fn assign(&mut self, name: &str, nl: usize, idxs: &[(Expr, usize)], rhs: &Expr) -> RR<Flow> {
        let idx = match self.lookup(name) {
            Some(i) => i,
            None => return rerr(nl, "undefined variable"),
        };
        if idxs.is_empty() {
            let v = self.eval(rhs)?;
            self.vars[idx].1 = v;
            return Ok(Flow::Normal);
        }
        let k = idxs.len();
        let mut cur = self.vars[idx].1.clone();
        for (ie, il) in &idxs[..k - 1] {
            let iv = self.eval(ie)?;
            cur = index_get(&cur, &iv, *il)?;
        }
        let (ie, il) = &idxs[k - 1];
        let iv = self.eval(ie)?;
        let v = self.eval(rhs)?;
        store_index(&cur, &iv, v, *il)?;
        Ok(Flow::Normal)
    }

    fn exec(&mut self, s: &Stmt) -> RR<Flow> {
        match s {
            Stmt::Let(name, e) => {
                let v = self.eval(e)?;
                self.vars.push((name.clone(), v));
                Ok(Flow::Normal)
            }
            Stmt::Assign(name, nl, idxs, rhs) => self.assign(name, *nl, idxs, rhs),
            Stmt::ExprS(e) => {
                self.eval(e)?;
                Ok(Flow::Normal)
            }
            Stmt::Print(e) => {
                let v = self.eval(e)?;
                let mut st = Vec::new();
                fmt_val(&v, &mut st, &mut self.out);
                self.out.push('\n');
                Ok(Flow::Normal)
            }
            Stmt::If(c, line, then, els) => {
                let cv = self.eval(c)?;
                if as_int(&cv, *line)? != 0 {
                    self.exec_block(then)
                } else if let Some(e) = els {
                    self.exec_block(e)
                } else {
                    Ok(Flow::Normal)
                }
            }
            Stmt::While(c, line, body) => {
                loop {
                    let cv = self.eval(c)?;
                    let n = as_int(&cv, *line)?;
                    if n == 0 {
                        break;
                    }
                    match self.exec_block(body)? {
                        Flow::Break => break,
                        Flow::Return(v) => return Ok(Flow::Return(v)),
                        _ => {}
                    }
                }
                Ok(Flow::Normal)
            }
            Stmt::Break => Ok(Flow::Break),
            Stmt::Continue => Ok(Flow::Continue),
            Stmt::Return(e) => {
                let v = match e {
                    Some(e) => self.eval(e)?,
                    None => Val::Int(0),
                };
                Ok(Flow::Return(v))
            }
            Stmt::Block(b) => self.exec_block(b),
        }
    }

    fn call(&mut self, idx: usize, args: Vec<Val>) -> RR<Val> {
        let f = self.funcs[idx].clone();
        let base = self.vars.len();
        let saved = self.base;
        for (p, v) in f.params.iter().zip(args.into_iter()) {
            self.vars.push((p.clone(), v));
        }
        self.base = base;
        self.depth += 1;
        let r = self.exec_block(&f.body);
        self.depth -= 1;
        self.vars.truncate(base);
        self.base = saved;
        match r? {
            Flow::Return(v) => Ok(v),
            _ => Ok(Val::Int(0)),
        }
    }

    fn call_expr(&mut self, name: &str, args: &[Expr], line: usize) -> RR<Val> {
        let idx = match self.fmap.get(name) {
            Some(&i) => i,
            None => return rerr(line, "undefined function"),
        };
        if args.len() != self.funcs[idx].params.len() {
            return rerr(line, "wrong argument count");
        }
        let mut vals = Vec::with_capacity(args.len());
        for a in args {
            vals.push(self.eval(a)?);
        }
        if self.depth >= 1000 {
            return rerr(line, "stack overflow");
        }
        self.call(idx, vals)
    }

    fn eval(&mut self, e: &Expr) -> RR<Val> {
        match e {
            Expr::Int(n) => Ok(Val::Int(*n)),
            Expr::Var(name, line) => match self.lookup(name) {
                Some(i) => Ok(self.vars[i].1.clone()),
                None => rerr(*line, "undefined variable"),
            },
            Expr::Group(x) => self.eval(x),
            Expr::Index(a, i, line) => {
                let av = self.eval(a)?;
                let iv = self.eval(i)?;
                index_get(&av, &iv, *line)
            }
            Expr::Call(name, args, line) => self.call_expr(name, args, *line),
            Expr::ArrayLit(elems) => {
                let mut v = Vec::with_capacity(elems.len());
                for x in elems {
                    v.push(self.eval(x)?);
                }
                Ok(Val::Arr(Rc::new(RefCell::new(v))))
            }
            Expr::NewArr(x, line) => {
                let v = self.eval(x)?;
                let n = as_int(&v, *line)?;
                if n < 0 {
                    return rerr(*line, "negative size");
                }
                Ok(Val::Arr(Rc::new(RefCell::new(vec![Val::Int(0); n as usize]))))
            }
            Expr::Len(x, line) => {
                let v = self.eval(x)?;
                match v {
                    Val::Arr(a) => {
                        let l = a.borrow().len() as i64;
                        Ok(Val::Int(l))
                    }
                    _ => rerr(*line, "type error"),
                }
            }
            Expr::Neg(x, line) => {
                let v = self.eval(x)?;
                let n = as_int(&v, *line)?;
                match n.checked_neg() {
                    Some(r) => Ok(Val::Int(r)),
                    None => rerr(*line, "overflow"),
                }
            }
            Expr::Not(x, line) => {
                let v = self.eval(x)?;
                let n = as_int(&v, *line)?;
                Ok(Val::Int((n == 0) as i64))
            }
            Expr::Bin(op, a, b, line) => {
                let av = self.eval(a)?;
                let bv = self.eval(b)?;
                binop(*op, &av, &bv, *line)
            }
            Expr::And(a, b, line) => {
                let av = self.eval(a)?;
                if as_int(&av, *line)? == 0 {
                    return Ok(Val::Int(0));
                }
                let bv = self.eval(b)?;
                Ok(Val::Int((as_int(&bv, *line)? != 0) as i64))
            }
            Expr::Or(a, b, line) => {
                let av = self.eval(a)?;
                if as_int(&av, *line)? != 0 {
                    return Ok(Val::Int(1));
                }
                let bv = self.eval(b)?;
                Ok(Val::Int((as_int(&bv, *line)? != 0) as i64))
            }
        }
    }
}

fn run(src: Vec<u8>) {
    let toks = lex(&src);
    let mut p = Parser {
        toks,
        pos: 0,
        scopes: Vec::new(),
        fnames: HashSet::new(),
        loop_depth: 0,
        in_func: false,
    };
    let (funcs, top) = match p.program() {
        Ok(x) => x,
        Err(line) => {
            println!("SYNTAX ERROR line {}", line);
            return;
        }
    };
    let mut it = Interp {
        funcs: Vec::new(),
        fmap: HashMap::new(),
        vars: Vec::new(),
        base: 0,
        depth: 0,
        out: String::new(),
    };
    for (i, f) in funcs.into_iter().enumerate() {
        it.fmap.insert(f.name.clone(), i);
        it.funcs.push(Rc::new(f));
    }
    let mut result: RR<()> = Ok(());
    for s in top.iter() {
        if let Err(e) = it.exec(s) {
            result = Err(e);
            break;
        }
    }
    let stdout = std::io::stdout();
    let mut lock = stdout.lock();
    let _ = lock.write_all(it.out.as_bytes());
    if let Err(e) = result {
        let _ = writeln!(lock, "RUNTIME ERROR line {}: {}", e.line, e.kind);
    }
    let _ = lock.flush();
}

fn main() {
    let mut src = Vec::new();
    std::io::stdin().read_to_end(&mut src).unwrap();
    let h = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(move || run(src))
        .unwrap();
    h.join().unwrap();
}
```