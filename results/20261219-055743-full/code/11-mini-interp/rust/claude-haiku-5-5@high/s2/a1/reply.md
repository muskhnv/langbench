## Approach

The program runs in three phases: lex, parse with static checks, then interpret.

- **Lexer:** Produces tokens with line numbers, using longest match. An invalid token (bad character, lone `&`/`|`, or an integer above `i64::MAX`) is emitted as a `Bad` token, and lexing stops there. The parser reports it only when it reaches that token, so any earlier syntax error still wins.
- **Parser:** Recursive descent. Each token is checked as it is consumed, so the first token that cannot continue the program is the error token. Assignment is handled by parsing an expression first and then checking that it is a valid target, which puts the error on the `=` for invalid targets. The static rules are checked during parsing: loop depth for `break`/`continue`, function depth for `return`, duplicate function names, duplicate parameters, and duplicate `let` names per block. Running out of tokens reports the line of the last real token.
- **Interpreter:** Scopes are a stack of vectors, and each function call sees only the scopes above its frame base. Arrays are `Rc<RefCell<Vec<Val>>>`, so assignment shares references and `==` on arrays compares identity. Output is buffered and flushed at the end, followed by the runtime error line if one occurred. Printing tracks the arrays currently being printed to emit `[...]` for cycles. The program runs on a thread with a 256 MB stack so that 1000-deep recursion is safe.

I have not compiled or run this; I checked the trickier cases (error token placement, short-circuiting, `MIN % -1`, the call-depth limit) by reading through the code.

```rust
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};
use std::rc::Rc;

#[derive(Clone, Debug, PartialEq)]
enum T {
    Int(i64),
    Id(String),
    Kw(&'static str),
    Sym(&'static str),
    Bad,
}

static KEYWORDS: [&str; 11] = [
    "fn", "let", "if", "else", "while", "break", "continue", "return", "print", "array", "len",
];

fn lex(src: &[u8]) -> Vec<(T, usize)> {
    let mut toks: Vec<(T, usize)> = Vec::new();
    let n = src.len();
    let mut i = 0usize;
    let mut line = 1usize;
    while i < n {
        let c = src[i];
        if c == b'\n' {
            line += 1;
            i += 1;
            continue;
        }
        if c == b' ' || c == b'\t' || c == b'\r' {
            i += 1;
            continue;
        }
        if c == b'#' {
            while i < n && src[i] != b'\n' {
                i += 1;
            }
            continue;
        }
        if c.is_ascii_digit() {
            let start = i;
            while i < n && src[i].is_ascii_digit() {
                i += 1;
            }
            let mut v: i128 = 0;
            let mut ok = true;
            for &d in &src[start..i] {
                v = v * 10 + (d - b'0') as i128;
                if v > i64::MAX as i128 {
                    ok = false;
                    break;
                }
            }
            if ok {
                toks.push((T::Int(v as i64), line));
            } else {
                toks.push((T::Bad, line));
                return toks;
            }
            continue;
        }
        if c.is_ascii_alphabetic() || c == b'_' {
            let start = i;
            while i < n && (src[i].is_ascii_alphanumeric() || src[i] == b'_') {
                i += 1;
            }
            let s = std::str::from_utf8(&src[start..i]).unwrap();
            let t = match KEYWORDS.iter().find(|k| **k == s) {
                Some(k) => T::Kw(*k),
                None => T::Id(s.to_string()),
            };
            toks.push((t, line));
            continue;
        }
        let two: Option<&'static str> = if i + 1 < n {
            match (c, src[i + 1]) {
                (b'=', b'=') => Some("=="),
                (b'!', b'=') => Some("!="),
                (b'<', b'=') => Some("<="),
                (b'>', b'=') => Some(">="),
                (b'&', b'&') => Some("&&"),
                (b'|', b'|') => Some("||"),
                _ => None,
            }
        } else {
            None
        };
        if let Some(s) = two {
            toks.push((T::Sym(s), line));
            i += 2;
            continue;
        }
        let one: Option<&'static str> = match c {
            b'+' => Some("+"),
            b'-' => Some("-"),
            b'*' => Some("*"),
            b'/' => Some("/"),
            b'%' => Some("%"),
            b'<' => Some("<"),
            b'>' => Some(">"),
            b'!' => Some("!"),
            b'=' => Some("="),
            b'(' => Some("("),
            b')' => Some(")"),
            b'[' => Some("["),
            b']' => Some("]"),
            b'{' => Some("{"),
            b'}' => Some("}"),
            b',' => Some(","),
            b';' => Some(";"),
            _ => None,
        };
        match one {
            Some(s) => {
                toks.push((T::Sym(s), line));
                i += 1;
            }
            None => {
                toks.push((T::Bad, line));
                return toks;
            }
        }
    }
    toks
}

#[derive(Clone, Copy)]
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
    Bin(BinOp, Box<Expr>, Box<Expr>, usize),
    And(Box<Expr>, Box<Expr>, usize),
    Or(Box<Expr>, Box<Expr>, usize),
    Neg(Box<Expr>, usize),
    Not(Box<Expr>, usize),
    Index(Box<Expr>, Box<Expr>, usize),
    Call(String, Vec<Expr>, usize),
    ArrNew(Box<Expr>, usize),
    Len(Box<Expr>, usize),
    ArrLit(Vec<Expr>),
}

enum Stmt {
    Let(String, Expr),
    Assign(String, usize, Expr),
    IndexAssign(String, usize, Vec<(Expr, usize)>, Expr),
    ExprS(Expr),
    Print(Expr),
    If(Expr, usize, Vec<Stmt>, Option<Vec<Stmt>>),
    While(Expr, usize, Vec<Stmt>),
    Break,
    Continue,
    Return(Option<Expr>),
    Block(Vec<Stmt>),
}

struct FuncDef {
    name: String,
    params: Vec<String>,
    body: Vec<Stmt>,
}

type PR<X> = Result<X, usize>;

struct Parser {
    toks: Vec<(T, usize)>,
    pos: usize,
    decl: Vec<Vec<String>>,
    loop_depth: usize,
    in_fn: bool,
    fn_names: HashSet<String>,
    funcs: Vec<FuncDef>,
}

fn to_target(e: Expr) -> Result<(String, usize, Vec<(Expr, usize)>), ()> {
    let mut idxs: Vec<(Expr, usize)> = Vec::new();
    let mut cur = e;
    loop {
        match cur {
            Expr::Index(b, i, l) => {
                idxs.push((*i, l));
                cur = *b;
            }
            Expr::Var(n, nl) => {
                idxs.reverse();
                return Ok((n, nl, idxs));
            }
            _ => return Err(()),
        }
    }
}

impl Parser {
    fn cur_line(&self) -> usize {
        if self.pos < self.toks.len() {
            self.toks[self.pos].1
        } else {
            self.toks.last().map(|t| t.1).unwrap_or(0)
        }
    }

    fn peek_sym(&self, s: &str) -> bool {
        match self.toks.get(self.pos) {
            Some((T::Sym(x), _)) => *x == s,
            _ => false,
        }
    }

    fn peek_kw(&self, s: &str) -> bool {
        match self.toks.get(self.pos) {
            Some((T::Kw(x), _)) => *x == s,
            _ => false,
        }
    }

    fn expect_sym(&mut self, s: &str) -> PR<()> {
        if self.peek_sym(s) {
            self.pos += 1;
            Ok(())
        } else {
            Err(self.cur_line())
        }
    }

    fn ident(&mut self) -> PR<(String, usize)> {
        let line = self.cur_line();
        match self.toks.get(self.pos) {
            Some((T::Id(name), _)) => {
                let n = name.clone();
                self.pos += 1;
                Ok((n, line))
            }
            _ => Err(line),
        }
    }

    fn program(&mut self) -> PR<Vec<Stmt>> {
        self.decl.push(Vec::new());
        let mut stmts = Vec::new();
        while self.pos < self.toks.len() {
            if self.peek_kw("fn") {
                self.funcdef()?;
            } else {
                stmts.push(self.statement()?);
            }
        }
        Ok(stmts)
    }

    fn funcdef(&mut self) -> PR<()> {
        self.pos += 1;
        let (name, nl) = self.ident()?;
        if self.fn_names.contains(&name) {
            return Err(nl);
        }
        self.fn_names.insert(name.clone());
        self.expect_sym("(")?;
        let mut params: Vec<String> = Vec::new();
        if !self.peek_sym(")") {
            loop {
                let (p, pl) = self.ident()?;
                if params.contains(&p) {
                    return Err(pl);
                }
                params.push(p);
                if self.peek_sym(",") {
                    self.pos += 1;
                } else {
                    break;
                }
            }
        }
        self.expect_sym(")")?;
        let saved_loop = self.loop_depth;
        let saved_fn = self.in_fn;
        self.loop_depth = 0;
        self.in_fn = true;
        self.decl.push(params.clone());
        let body = self.block_stmts()?;
        self.decl.pop();
        self.loop_depth = saved_loop;
        self.in_fn = saved_fn;
        self.funcs.push(FuncDef { name, params, body });
        Ok(())
    }

    fn block(&mut self) -> PR<Vec<Stmt>> {
        self.decl.push(Vec::new());
        let s = self.block_stmts()?;
        self.decl.pop();
        Ok(s)
    }

    fn block_stmts(&mut self) -> PR<Vec<Stmt>> {
        self.expect_sym("{")?;
        let mut v = Vec::new();
        while !self.peek_sym("}") {
            v.push(self.statement()?);
        }
        self.pos += 1;
        Ok(v)
    }

    fn ifstmt(&mut self) -> PR<Stmt> {
        let kw_line = self.cur_line();
        self.pos += 1;
        self.expect_sym("(")?;
        let c = self.expr()?;
        self.expect_sym(")")?;
        let then = self.block()?;
        let els = if self.peek_kw("else") {
            self.pos += 1;
            if self.peek_kw("if") {
                Some(vec![self.ifstmt()?])
            } else {
                Some(self.block()?)
            }
        } else {
            None
        };
        Ok(Stmt::If(c, kw_line, then, els))
    }

    fn statement(&mut self) -> PR<Stmt> {
        let kw_line = self.cur_line();
        if self.peek_kw("let") {
            self.pos += 1;
            let (name, nl) = self.ident()?;
            if self.decl.last().unwrap().iter().any(|n| *n == name) {
                return Err(nl);
            }
            self.decl.last_mut().unwrap().push(name.clone());
            self.expect_sym("=")?;
            let e = self.expr()?;
            self.expect_sym(";")?;
            return Ok(Stmt::Let(name, e));
        }
        if self.peek_kw("print") {
            self.pos += 1;
            let e = self.expr()?;
            self.expect_sym(";")?;
            return Ok(Stmt::Print(e));
        }
        if self.peek_kw("if") {
            return self.ifstmt();
        }
        if self.peek_kw("while") {
            self.pos += 1;
            self.expect_sym("(")?;
            let c = self.expr()?;
            self.expect_sym(")")?;
            self.loop_depth += 1;
            let body = self.block()?;
            self.loop_depth -= 1;
            return Ok(Stmt::While(c, kw_line, body));
        }
        if self.peek_kw("break") {
            if self.loop_depth == 0 {
                return Err(kw_line);
            }
            self.pos += 1;
            self.expect_sym(";")?;
            return Ok(Stmt::Break);
        }
        if self.peek_kw("continue") {
            if self.loop_depth == 0 {
                return Err(kw_line);
            }
            self.pos += 1;
            self.expect_sym(";")?;
            return Ok(Stmt::Continue);
        }
        if self.peek_kw("return") {
            if !self.in_fn {
                return Err(kw_line);
            }
            self.pos += 1;
            if self.peek_sym(";") {
                self.pos += 1;
                return Ok(Stmt::Return(None));
            }
            let e = self.expr()?;
            self.expect_sym(";")?;
            return Ok(Stmt::Return(Some(e)));
        }
        if self.peek_sym("{") {
            let b = self.block()?;
            return Ok(Stmt::Block(b));
        }
        let e = self.expr()?;
        if self.peek_sym("=") {
            let eq_line = self.cur_line();
            let (name, nl, idxs) = match to_target(e) {
                Ok(t) => t,
                Err(()) => return Err(eq_line),
            };
            self.pos += 1;
            let rhs = self.expr()?;
            self.expect_sym(";")?;
            return Ok(if idxs.is_empty() {
                Stmt::Assign(name, nl, rhs)
            } else {
                Stmt::IndexAssign(name, nl, idxs, rhs)
            });
        }
        self.expect_sym(";")?;
        Ok(Stmt::ExprS(e))
    }

    fn expr(&mut self) -> PR<Expr> {
        let mut l = self.and_e()?;
        while self.peek_sym("||") {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.and_e()?;
            l = Expr::Or(Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn and_e(&mut self) -> PR<Expr> {
        let mut l = self.equality()?;
        while self.peek_sym("&&") {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.equality()?;
            l = Expr::And(Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn equality(&mut self) -> PR<Expr> {
        let l = self.relation()?;
        let op = if self.peek_sym("==") {
            BinOp::Eq
        } else if self.peek_sym("!=") {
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
        let op = if self.peek_sym("<") {
            BinOp::Lt
        } else if self.peek_sym("<=") {
            BinOp::Le
        } else if self.peek_sym(">") {
            BinOp::Gt
        } else if self.peek_sym(">=") {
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
            let op = if self.peek_sym("+") {
                BinOp::Add
            } else if self.peek_sym("-") {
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
            let op = if self.peek_sym("*") {
                BinOp::Mul
            } else if self.peek_sym("/") {
                BinOp::Div
            } else if self.peek_sym("%") {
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
        if self.peek_sym("-") {
            let line = self.cur_line();
            self.pos += 1;
            let e = self.unary()?;
            return Ok(Expr::Neg(Box::new(e), line));
        }
        if self.peek_sym("!") {
            let line = self.cur_line();
            self.pos += 1;
            let e = self.unary()?;
            return Ok(Expr::Not(Box::new(e), line));
        }
        self.postfix()
    }

    fn postfix(&mut self) -> PR<Expr> {
        let mut e = self.primary()?;
        while self.peek_sym("[") {
            let line = self.cur_line();
            self.pos += 1;
            let i = self.expr()?;
            self.expect_sym("]")?;
            e = Expr::Index(Box::new(e), Box::new(i), line);
        }
        Ok(e)
    }

    fn args(&mut self) -> PR<Vec<Expr>> {
        let mut v = vec![self.expr()?];
        while self.peek_sym(",") {
            self.pos += 1;
            v.push(self.expr()?);
        }
        Ok(v)
    }

    fn primary(&mut self) -> PR<Expr> {
        let line = self.cur_line();
        let tok = self.toks.get(self.pos).map(|t| t.0.clone());
        match tok {
            Some(T::Int(n)) => {
                self.pos += 1;
                Ok(Expr::Int(n))
            }
            Some(T::Id(name)) => {
                self.pos += 1;
                if self.peek_sym("(") {
                    self.pos += 1;
                    let args = if self.peek_sym(")") { Vec::new() } else { self.args()? };
                    self.expect_sym(")")?;
                    Ok(Expr::Call(name, args, line))
                } else {
                    Ok(Expr::Var(name, line))
                }
            }
            Some(T::Kw("array")) => {
                self.pos += 1;
                self.expect_sym("(")?;
                let e = self.expr()?;
                self.expect_sym(")")?;
                Ok(Expr::ArrNew(Box::new(e), line))
            }
            Some(T::Kw("len")) => {
                self.pos += 1;
                self.expect_sym("(")?;
                let e = self.expr()?;
                self.expect_sym(")")?;
                Ok(Expr::Len(Box::new(e), line))
            }
            Some(T::Sym("(")) => {
                self.pos += 1;
                let e = self.expr()?;
                self.expect_sym(")")?;
                Ok(e)
            }
            Some(T::Sym("[")) => {
                self.pos += 1;
                let elems = if self.peek_sym("]") { Vec::new() } else { self.args()? };
                self.expect_sym("]")?;
                Ok(Expr::ArrLit(elems))
            }
            _ => Err(self.cur_line()),
        }
    }
}

#[derive(Clone)]
enum Val {
    I(i64),
    A(Rc<RefCell<Vec<Val>>>),
}

enum Flow {
    Normal,
    Break,
    Continue,
    Return(Val),
}

struct RtErr {
    line: usize,
    kind: &'static str,
}

type R<X> = Result<X, RtErr>;

fn rt<X>(line: usize, kind: &'static str) -> R<X> {
    Err(RtErr { line, kind })
}

fn int_of(v: &Val, line: usize) -> R<i64> {
    match v {
        Val::I(n) => Ok(*n),
        _ => rt(line, "type error"),
    }
}

fn new_arr(v: Vec<Val>) -> Val {
    Val::A(Rc::new(RefCell::new(v)))
}

fn index_get(bv: &Val, iv: &Val, line: usize) -> R<Val> {
    let a = match bv {
        Val::A(a) => a.clone(),
        _ => return rt(line, "type error"),
    };
    let i = int_of(iv, line)?;
    let v = a.borrow();
    if i < 0 || (i as u64) >= v.len() as u64 {
        return rt(line, "index out of range");
    }
    let r = v[i as usize].clone();
    Ok(r)
}

fn binop(op: BinOp, a: Val, b: Val, line: usize) -> R<Val> {
    match op {
        BinOp::Eq | BinOp::Ne => {
            let eq = match (&a, &b) {
                (Val::I(x), Val::I(y)) => x == y,
                (Val::A(x), Val::A(y)) => Rc::ptr_eq(x, y),
                _ => return rt(line, "type error"),
            };
            let r = if let BinOp::Eq = op { eq } else { !eq };
            Ok(Val::I(r as i64))
        }
        _ => {
            let x = int_of(&a, line)?;
            let y = int_of(&b, line)?;
            let v: i64 = match op {
                BinOp::Add => x.checked_add(y).ok_or(RtErr { line, kind: "overflow" })?,
                BinOp::Sub => x.checked_sub(y).ok_or(RtErr { line, kind: "overflow" })?,
                BinOp::Mul => x.checked_mul(y).ok_or(RtErr { line, kind: "overflow" })?,
                BinOp::Div => {
                    if y == 0 {
                        return rt(line, "division by zero");
                    }
                    x.checked_div(y).ok_or(RtErr { line, kind: "overflow" })?
                }
                BinOp::Mod => {
                    if y == 0 {
                        return rt(line, "division by zero");
                    }
                    x.wrapping_rem(y)
                }
                BinOp::Lt => (x < y) as i64,
                BinOp::Le => (x <= y) as i64,
                BinOp::Gt => (x > y) as i64,
                BinOp::Ge => (x >= y) as i64,
                _ => unreachable!(),
            };
            Ok(Val::I(v))
        }
    }
}

fn fmt_val(v: &Val, stack: &mut Vec<*const RefCell<Vec<Val>>>, out: &mut String) {
    match v {
        Val::I(n) => out.push_str(&n.to_string()),
        Val::A(a) => {
            let p = Rc::as_ptr(a);
            if stack.contains(&p) {
                out.push_str("[...]");
                return;
            }
            stack.push(p);
            out.push('[');
            {
                let items = a.borrow();
                for (i, x) in items.iter().enumerate() {
                    if i > 0 {
                        out.push_str(", ");
                    }
                    fmt_val(x, stack, out);
                }
            }
            out.push(']');
            stack.pop();
        }
    }
}

struct Interp {
    funcs: HashMap<String, Rc<FuncDef>>,
    scopes: Vec<Vec<(String, Val)>>,
    frame_base: usize,
    depth: usize,
    out: String,
}

impl Interp {
    fn find(&self, name: &str) -> Option<(usize, usize)> {
        for si in (self.frame_base..self.scopes.len()).rev() {
            if let Some(vi) = self.scopes[si].iter().position(|(n, _)| n.as_str() == name) {
                return Some((si, vi));
            }
        }
        None
    }

    fn eval(&mut self, e: &Expr) -> R<Val> {
        match e {
            Expr::Int(n) => Ok(Val::I(*n)),
            Expr::Var(name, line) => match self.find(name) {
                Some((s, v)) => Ok(self.scopes[s][v].1.clone()),
                None => rt(*line, "undefined variable"),
            },
            Expr::Bin(op, l, r, line) => {
                let a = self.eval(l)?;
                let b = self.eval(r)?;
                binop(*op, a, b, *line)
            }
            Expr::And(l, r, line) => {
                let a = self.eval(l)?;
                if int_of(&a, *line)? == 0 {
                    return Ok(Val::I(0));
                }
                let b = self.eval(r)?;
                Ok(Val::I((int_of(&b, *line)? != 0) as i64))
            }
            Expr::Or(l, r, line) => {
                let a = self.eval(l)?;
                if int_of(&a, *line)? != 0 {
                    return Ok(Val::I(1));
                }
                let b = self.eval(r)?;
                Ok(Val::I((int_of(&b, *line)? != 0) as i64))
            }
            Expr::Neg(x, line) => {
                let v = self.eval(x)?;
                let n = int_of(&v, *line)?;
                match n.checked_neg() {
                    Some(m) => Ok(Val::I(m)),
                    None => rt(*line, "overflow"),
                }
            }
            Expr::Not(x, line) => {
                let v = self.eval(x)?;
                let n = int_of(&v, *line)?;
                Ok(Val::I((n == 0) as i64))
            }
            Expr::Index(b, i, line) => {
                let bv = self.eval(b)?;
                let iv = self.eval(i)?;
                index_get(&bv, &iv, *line)
            }
            Expr::Call(name, args, line) => self.call(name, args, *line),
            Expr::ArrNew(x, line) => {
                let v = self.eval(x)?;
                let n = int_of(&v, *line)?;
                if n < 0 {
                    return rt(*line, "negative size");
                }
                Ok(new_arr(vec![Val::I(0); n as usize]))
            }
            Expr::Len(x, line) => {
                let v = self.eval(x)?;
                match v {
                    Val::A(a) => {
                        let len = a.borrow().len();
                        Ok(Val::I(len as i64))
                    }
                    _ => rt(*line, "type error"),
                }
            }
            Expr::ArrLit(items) => {
                let mut vs = Vec::with_capacity(items.len());
                for it in items {
                    vs.push(self.eval(it)?);
                }
                Ok(new_arr(vs))
            }
        }
    }

    fn call(&mut self, name: &str, args: &[Expr], line: usize) -> R<Val> {
        let f = match self.funcs.get(name) {
            Some(f) => f.clone(),
            None => return rt(line, "undefined function"),
        };
        if args.len() != f.params.len() {
            return rt(line, "wrong argument count");
        }
        let mut vals = Vec::with_capacity(args.len());
        for a in args {
            vals.push(self.eval(a)?);
        }
        if self.depth >= 1000 {
            return rt(line, "stack overflow");
        }
        self.depth += 1;
        let saved_base = self.frame_base;
        let saved_len = self.scopes.len();
        self.frame_base = saved_len;
        let scope: Vec<(String, Val)> = f.params.iter().cloned().zip(vals).collect();
        self.scopes.push(scope);
        let flow = self.exec_stmts(&f.body)?;
        self.scopes.truncate(saved_len);
        self.frame_base = saved_base;
        self.depth -= 1;
        Ok(match flow {
            Flow::Return(v) => v,
            _ => Val::I(0),
        })
    }

    fn exec_stmts(&mut self, stmts: &[Stmt]) -> R<Flow> {
        for s in stmts {
            match self.exec(s)? {
                Flow::Normal => {}
                f => return Ok(f),
            }
        }
        Ok(Flow::Normal)
    }

    fn exec_block(&mut self, stmts: &[Stmt]) -> R<Flow> {
        self.scopes.push(Vec::new());
        let f = self.exec_stmts(stmts)?;
        self.scopes.pop();
        Ok(f)
    }

    fn exec(&mut self, s: &Stmt) -> R<Flow> {
        match s {
            Stmt::Let(name, e) => {
                let v = self.eval(e)?;
                self.scopes.last_mut().unwrap().push((name.clone(), v));
            }
            Stmt::Assign(name, line, e) => {
                let (si, vi) = match self.find(name) {
                    Some(p) => p,
                    None => return rt(*line, "undefined variable"),
                };
                let v = self.eval(e)?;
                self.scopes[si][vi].1 = v;
            }
            Stmt::IndexAssign(name, nline, idxs, e) => {
                let (si, vi) = match self.find(name) {
                    Some(p) => p,
                    None => return rt(*nline, "undefined variable"),
                };
                let mut cur = self.scopes[si][vi].1.clone();
                let k = idxs.len();
                for (ie, il) in &idxs[..k - 1] {
                    let iv = self.eval(ie)?;
                    cur = index_get(&cur, &iv, *il)?;
                }
                let (le, ll) = &idxs[k - 1];
                let ik = self.eval(le)?;
                let v = self.eval(e)?;
                let arr = match &cur {
                    Val::A(a) => a.clone(),
                    _ => return rt(*ll, "type error"),
                };
                let i = int_of(&ik, *ll)?;
                let len = arr.borrow().len();
                if i < 0 || (i as u64) >= len as u64 {
                    return rt(*ll, "index out of range");
                }
                arr.borrow_mut()[i as usize] = v;
            }
            Stmt::ExprS(e) => {
                self.eval(e)?;
            }
            Stmt::Print(e) => {
                let v = self.eval(e)?;
                let mut stack = Vec::new();
                fmt_val(&v, &mut stack, &mut self.out);
                self.out.push('\n');
            }
            Stmt::If(c, line, then, els) => {
                let cv = self.eval(c)?;
                let n = int_of(&cv, *line)?;
                if n != 0 {
                    return self.exec_block(then);
                } else if let Some(b) = els {
                    return self.exec_block(b);
                }
            }
            Stmt::While(c, line, body) => loop {
                let cv = self.eval(c)?;
                let n = int_of(&cv, *line)?;
                if n == 0 {
                    break;
                }
                match self.exec_block(body)? {
                    Flow::Break => break,
                    Flow::Return(v) => return Ok(Flow::Return(v)),
                    _ => {}
                }
            },
            Stmt::Break => return Ok(Flow::Break),
            Stmt::Continue => return Ok(Flow::Continue),
            Stmt::Return(e) => {
                let v = match e {
                    Some(e) => self.eval(e)?,
                    None => Val::I(0),
                };
                return Ok(Flow::Return(v));
            }
            Stmt::Block(b) => return self.exec_block(b),
        }
        Ok(Flow::Normal)
    }
}

fn run() {
    let mut src = Vec::new();
    std::io::stdin().read_to_end(&mut src).unwrap();
    let toks = lex(&src);
    let mut p = Parser {
        toks,
        pos: 0,
        decl: Vec::new(),
        loop_depth: 0,
        in_fn: false,
        fn_names: HashSet::new(),
        funcs: Vec::new(),
    };
    let stmts = match p.program() {
        Ok(s) => s,
        Err(line) => {
            println!("SYNTAX ERROR line {}", line);
            return;
        }
    };
    let func_list = std::mem::take(&mut p.funcs);
    let mut funcs = HashMap::new();
    for f in func_list {
        funcs.insert(f.name.clone(), Rc::new(f));
    }
    let mut it = Interp {
        funcs,
        scopes: vec![Vec::new()],
        frame_base: 0,
        depth: 0,
        out: String::new(),
    };
    let res = it.exec_stmts(&stmts);
    let mut s = it.out;
    if let Err(e) = res {
        s.push_str(&format!("RUNTIME ERROR line {}: {}\n", e.line, e.kind));
    }
    std::io::stdout().write_all(s.as_bytes()).unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```