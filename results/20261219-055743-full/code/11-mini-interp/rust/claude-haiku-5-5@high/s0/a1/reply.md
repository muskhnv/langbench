This is a complete single-file Rust interpreter. It lexes the source, parses it with a recursive-descent parser that checks the static rules as it goes (reporting the first bad token), then runs the program with a tree-walking evaluator. Output is buffered so everything printed before a runtime error is kept. I have not compiled or run it.

```rust
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{self, Read, Write};
use std::rc::Rc;

#[derive(Clone, Debug)]
enum Tok {
    Int(i64),
    Id(String),
    Kw(&'static str),
    Sym(&'static str),
    Invalid,
}

static KEYWORDS: [&str; 11] = [
    "fn", "let", "if", "else", "while", "break", "continue", "return", "print", "array", "len",
];

fn lex(src: &[u8]) -> Vec<(Tok, usize)> {
    let mut toks = Vec::new();
    let mut i = 0usize;
    let mut line = 1usize;
    let n = src.len();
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
            let mut v: i64 = 0;
            let mut ok = true;
            for &d in &src[start..i] {
                let dv = (d - b'0') as i64;
                match v.checked_mul(10).and_then(|x| x.checked_add(dv)) {
                    Some(x) => v = x,
                    None => {
                        ok = false;
                        break;
                    }
                }
            }
            toks.push((if ok { Tok::Int(v) } else { Tok::Invalid }, line));
            continue;
        }
        if c.is_ascii_alphabetic() || c == b'_' {
            let start = i;
            while i < n && (src[i].is_ascii_alphanumeric() || src[i] == b'_') {
                i += 1;
            }
            let s = std::str::from_utf8(&src[start..i]).unwrap();
            let t = match KEYWORDS.iter().find(|k| **k == s) {
                Some(k) => Tok::Kw(*k),
                None => Tok::Id(s.to_string()),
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
            toks.push((Tok::Sym(s), line));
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
            Some(s) => toks.push((Tok::Sym(s), line)),
            None => toks.push((Tok::Invalid, line)),
        }
        i += 1;
    }
    toks
}

#[derive(Clone, Copy)]
enum BinOp {
    Add,
    Sub,
    Mul,
    Div,
    Rem,
    Lt,
    Le,
    Gt,
    Ge,
    Eq,
    Ne,
}

enum Expr {
    Int(i64),
    Var(usize, usize),
    Paren(Box<Expr>),
    Bin(BinOp, Box<Expr>, Box<Expr>, usize),
    And(Box<Expr>, Box<Expr>, usize),
    Or(Box<Expr>, Box<Expr>, usize),
    Neg(Box<Expr>, usize),
    Not(Box<Expr>, usize),
    Index(Box<Expr>, Box<Expr>, usize),
    Call(usize, Vec<Expr>, usize),
    ArrayLit(Vec<Expr>),
    NewArray(Box<Expr>, usize),
    Len(Box<Expr>, usize),
}

enum Stmt {
    Let(usize, Expr),
    Assign {
        id: usize,
        line: usize,
        idxs: Vec<(Expr, usize)>,
        val: Expr,
    },
    ExprS(Expr),
    Print(Expr),
    If {
        cond: Expr,
        line: usize,
        then: Vec<Stmt>,
        els: Option<Vec<Stmt>>,
    },
    While {
        cond: Expr,
        line: usize,
        body: Vec<Stmt>,
    },
    Break,
    Continue,
    Return(Option<Expr>),
    Block(Vec<Stmt>),
}

struct FuncDef {
    params: Vec<usize>,
    body: Vec<Stmt>,
}

struct Program {
    funcs: HashMap<usize, FuncDef>,
    top: Vec<Stmt>,
}

fn into_target(e: Expr) -> Option<(usize, usize, Vec<(Expr, usize)>)> {
    match e {
        Expr::Var(id, line) => Some((id, line, Vec::new())),
        Expr::Index(base, idx, bl) => {
            let (id, line, mut v) = into_target(*base)?;
            v.push((*idx, bl));
            Some((id, line, v))
        }
        _ => None,
    }
}

type PR<T> = Result<T, usize>;

struct Parser {
    toks: Vec<(Tok, usize)>,
    pos: usize,
    names: HashMap<String, usize>,
    funcs_seen: HashSet<usize>,
    loop_depth: usize,
    in_func: bool,
    scopes: Vec<HashSet<usize>>,
}

impl Parser {
    fn intern(&mut self, s: &str) -> usize {
        if let Some(&id) = self.names.get(s) {
            return id;
        }
        let id = self.names.len();
        self.names.insert(s.to_string(), id);
        id
    }

    fn cur_line(&self) -> usize {
        if self.pos < self.toks.len() {
            self.toks[self.pos].1
        } else {
            self.toks.last().map(|t| t.1).unwrap_or(1)
        }
    }

    fn at_sym(&self, s: &str) -> bool {
        matches!(self.toks.get(self.pos), Some((Tok::Sym(x), _)) if *x == s)
    }

    fn at_kw(&self, s: &str) -> bool {
        matches!(self.toks.get(self.pos), Some((Tok::Kw(x), _)) if *x == s)
    }

    fn expect_sym(&mut self, s: &str) -> PR<()> {
        if self.at_sym(s) {
            self.pos += 1;
            Ok(())
        } else {
            Err(self.cur_line())
        }
    }

    fn expect_ident(&mut self) -> PR<(usize, usize)> {
        let line = self.cur_line();
        let name = match self.toks.get(self.pos) {
            Some((Tok::Id(s), _)) => s.clone(),
            _ => return Err(line),
        };
        self.pos += 1;
        let id = self.intern(&name);
        Ok((id, line))
    }

    fn parse_program(&mut self) -> PR<Program> {
        let mut funcs = HashMap::new();
        let mut top = Vec::new();
        while self.pos < self.toks.len() {
            if self.at_kw("fn") {
                let (id, def) = self.parse_funcdef()?;
                funcs.insert(id, def);
            } else {
                let s = self.parse_stmt()?;
                top.push(s);
            }
        }
        Ok(Program { funcs, top })
    }

    fn parse_funcdef(&mut self) -> PR<(usize, FuncDef)> {
        self.pos += 1; // fn
        let (name, nline) = self.expect_ident()?;
        if !self.funcs_seen.insert(name) {
            return Err(nline);
        }
        self.expect_sym("(")?;
        let mut params = Vec::new();
        let mut scope = HashSet::new();
        if !self.at_sym(")") {
            loop {
                let (p, pl) = self.expect_ident()?;
                if !scope.insert(p) {
                    return Err(pl);
                }
                params.push(p);
                if self.at_sym(",") {
                    self.pos += 1;
                } else {
                    break;
                }
            }
        }
        self.expect_sym(")")?;
        self.expect_sym("{")?;
        let saved_loop = self.loop_depth;
        let saved_in = self.in_func;
        self.loop_depth = 0;
        self.in_func = true;
        self.scopes.push(scope);
        let body = self.parse_stmts_until_rbrace()?;
        self.scopes.pop();
        self.loop_depth = saved_loop;
        self.in_func = saved_in;
        Ok((name, FuncDef { params, body }))
    }

    fn parse_stmts_until_rbrace(&mut self) -> PR<Vec<Stmt>> {
        let mut v = Vec::new();
        loop {
            if self.at_sym("}") {
                self.pos += 1;
                return Ok(v);
            }
            if self.pos >= self.toks.len() {
                return Err(self.cur_line());
            }
            v.push(self.parse_stmt()?);
        }
    }

    fn parse_block(&mut self) -> PR<Vec<Stmt>> {
        self.expect_sym("{")?;
        self.scopes.push(HashSet::new());
        let r = self.parse_stmts_until_rbrace();
        self.scopes.pop();
        r
    }

    fn parse_if(&mut self) -> PR<Stmt> {
        let line = self.cur_line();
        self.pos += 1;
        self.expect_sym("(")?;
        let cond = self.parse_expr()?;
        self.expect_sym(")")?;
        let then = self.parse_block()?;
        let els = if self.at_kw("else") {
            self.pos += 1;
            if self.at_sym("{") {
                Some(self.parse_block()?)
            } else if self.at_kw("if") {
                let s = self.parse_if()?;
                Some(vec![s])
            } else {
                return Err(self.cur_line());
            }
        } else {
            None
        };
        Ok(Stmt::If {
            cond,
            line,
            then,
            els,
        })
    }

    fn parse_stmt(&mut self) -> PR<Stmt> {
        let line = self.cur_line();
        if self.pos >= self.toks.len() {
            return Err(line);
        }
        let t = self.toks[self.pos].0.clone();
        match t {
            Tok::Kw("let") => {
                self.pos += 1;
                let (id, nl) = self.expect_ident()?;
                if self.scopes.last().unwrap().contains(&id) {
                    return Err(nl);
                }
                self.scopes.last_mut().unwrap().insert(id);
                self.expect_sym("=")?;
                let e = self.parse_expr()?;
                self.expect_sym(";")?;
                Ok(Stmt::Let(id, e))
            }
            Tok::Kw("print") => {
                self.pos += 1;
                let e = self.parse_expr()?;
                self.expect_sym(";")?;
                Ok(Stmt::Print(e))
            }
            Tok::Kw("if") => self.parse_if(),
            Tok::Kw("while") => {
                self.pos += 1;
                self.expect_sym("(")?;
                let cond = self.parse_expr()?;
                self.expect_sym(")")?;
                self.loop_depth += 1;
                let body = self.parse_block()?;
                self.loop_depth -= 1;
                Ok(Stmt::While { cond, line, body })
            }
            Tok::Kw("break") => {
                if self.loop_depth == 0 {
                    return Err(line);
                }
                self.pos += 1;
                self.expect_sym(";")?;
                Ok(Stmt::Break)
            }
            Tok::Kw("continue") => {
                if self.loop_depth == 0 {
                    return Err(line);
                }
                self.pos += 1;
                self.expect_sym(";")?;
                Ok(Stmt::Continue)
            }
            Tok::Kw("return") => {
                if !self.in_func {
                    return Err(line);
                }
                self.pos += 1;
                if self.at_sym(";") {
                    self.pos += 1;
                    Ok(Stmt::Return(None))
                } else {
                    let e = self.parse_expr()?;
                    self.expect_sym(";")?;
                    Ok(Stmt::Return(Some(e)))
                }
            }
            Tok::Sym("{") => {
                let b = self.parse_block()?;
                Ok(Stmt::Block(b))
            }
            _ => {
                let e = self.parse_expr()?;
                if self.at_sym("=") {
                    let eq_line = self.cur_line();
                    let (id, nl, idxs) = match into_target(e) {
                        Some(t) => t,
                        None => return Err(eq_line),
                    };
                    self.pos += 1;
                    let v = self.parse_expr()?;
                    self.expect_sym(";")?;
                    Ok(Stmt::Assign {
                        id,
                        line: nl,
                        idxs,
                        val: v,
                    })
                } else {
                    self.expect_sym(";")?;
                    Ok(Stmt::ExprS(e))
                }
            }
        }
    }

    fn parse_expr(&mut self) -> PR<Expr> {
        let mut l = self.parse_and()?;
        while self.at_sym("||") {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.parse_and()?;
            l = Expr::Or(Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn parse_and(&mut self) -> PR<Expr> {
        let mut l = self.parse_equality()?;
        while self.at_sym("&&") {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.parse_equality()?;
            l = Expr::And(Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn parse_equality(&mut self) -> PR<Expr> {
        let l = self.parse_relation()?;
        let op = if self.at_sym("==") {
            Some(BinOp::Eq)
        } else if self.at_sym("!=") {
            Some(BinOp::Ne)
        } else {
            None
        };
        if let Some(op) = op {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.parse_relation()?;
            return Ok(Expr::Bin(op, Box::new(l), Box::new(r), line));
        }
        Ok(l)
    }

    fn parse_relation(&mut self) -> PR<Expr> {
        let l = self.parse_sum()?;
        let op = if self.at_sym("<") {
            Some(BinOp::Lt)
        } else if self.at_sym("<=") {
            Some(BinOp::Le)
        } else if self.at_sym(">") {
            Some(BinOp::Gt)
        } else if self.at_sym(">=") {
            Some(BinOp::Ge)
        } else {
            None
        };
        if let Some(op) = op {
            let line = self.cur_line();
            self.pos += 1;
            let r = self.parse_sum()?;
            return Ok(Expr::Bin(op, Box::new(l), Box::new(r), line));
        }
        Ok(l)
    }

    fn parse_sum(&mut self) -> PR<Expr> {
        let mut l = self.parse_product()?;
        loop {
            let op = if self.at_sym("+") {
                BinOp::Add
            } else if self.at_sym("-") {
                BinOp::Sub
            } else {
                break;
            };
            let line = self.cur_line();
            self.pos += 1;
            let r = self.parse_product()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn parse_product(&mut self) -> PR<Expr> {
        let mut l = self.parse_unary()?;
        loop {
            let op = if self.at_sym("*") {
                BinOp::Mul
            } else if self.at_sym("/") {
                BinOp::Div
            } else if self.at_sym("%") {
                BinOp::Rem
            } else {
                break;
            };
            let line = self.cur_line();
            self.pos += 1;
            let r = self.parse_unary()?;
            l = Expr::Bin(op, Box::new(l), Box::new(r), line);
        }
        Ok(l)
    }

    fn parse_unary(&mut self) -> PR<Expr> {
        if self.at_sym("-") {
            let line = self.cur_line();
            self.pos += 1;
            let e = self.parse_unary()?;
            return Ok(Expr::Neg(Box::new(e), line));
        }
        if self.at_sym("!") {
            let line = self.cur_line();
            self.pos += 1;
            let e = self.parse_unary()?;
            return Ok(Expr::Not(Box::new(e), line));
        }
        self.parse_postfix()
    }

    fn parse_postfix(&mut self) -> PR<Expr> {
        let mut e = self.parse_primary()?;
        while self.at_sym("[") {
            let line = self.cur_line();
            self.pos += 1;
            let idx = self.parse_expr()?;
            self.expect_sym("]")?;
            e = Expr::Index(Box::new(e), Box::new(idx), line);
        }
        Ok(e)
    }

    fn parse_args(&mut self) -> PR<Vec<Expr>> {
        let mut v = vec![self.parse_expr()?];
        while self.at_sym(",") {
            self.pos += 1;
            v.push(self.parse_expr()?);
        }
        Ok(v)
    }

    fn parse_primary(&mut self) -> PR<Expr> {
        let line = self.cur_line();
        if self.pos >= self.toks.len() {
            return Err(line);
        }
        let t = self.toks[self.pos].0.clone();
        match t {
            Tok::Int(v) => {
                self.pos += 1;
                Ok(Expr::Int(v))
            }
            Tok::Id(s) => {
                self.pos += 1;
                let id = self.intern(&s);
                if self.at_sym("(") {
                    self.pos += 1;
                    let args = if self.at_sym(")") {
                        Vec::new()
                    } else {
                        self.parse_args()?
                    };
                    self.expect_sym(")")?;
                    Ok(Expr::Call(id, args, line))
                } else {
                    Ok(Expr::Var(id, line))
                }
            }
            Tok::Kw("array") => {
                self.pos += 1;
                self.expect_sym("(")?;
                let e = self.parse_expr()?;
                self.expect_sym(")")?;
                Ok(Expr::NewArray(Box::new(e), line))
            }
            Tok::Kw("len") => {
                self.pos += 1;
                self.expect_sym("(")?;
                let e = self.parse_expr()?;
                self.expect_sym(")")?;
                Ok(Expr::Len(Box::new(e), line))
            }
            Tok::Sym("(") => {
                self.pos += 1;
                let e = self.parse_expr()?;
                self.expect_sym(")")?;
                Ok(Expr::Paren(Box::new(e)))
            }
            Tok::Sym("[") => {
                self.pos += 1;
                let args = if self.at_sym("]") {
                    Vec::new()
                } else {
                    self.parse_args()?
                };
                self.expect_sym("]")?;
                Ok(Expr::ArrayLit(args))
            }
            _ => Err(line),
        }
    }
}

// ---------------- Runtime ----------------

#[derive(Clone)]
enum Value {
    Int(i64),
    Arr(Rc<RefCell<Vec<Value>>>),
}

enum Flow {
    Normal,
    Break,
    Continue,
    Return(Value),
}

type EResult<T> = Result<T, (usize, &'static str)>;

fn as_int(v: &Value, line: usize) -> EResult<i64> {
    match v {
        Value::Int(i) => Ok(*i),
        _ => Err((line, "type error")),
    }
}

fn index_get(c: &Value, i: &Value, line: usize) -> EResult<Value> {
    let r = match c {
        Value::Arr(r) => r,
        _ => return Err((line, "type error")),
    };
    let i = match i {
        Value::Int(i) => *i,
        _ => return Err((line, "type error")),
    };
    let b = r.borrow();
    if i < 0 || (i as u64) >= b.len() as u64 {
        return Err((line, "index out of range"));
    }
    let v = b[i as usize].clone();
    Ok(v)
}

fn arith(op: BinOp, a: &Value, b: &Value, line: usize) -> EResult<Value> {
    if matches!(op, BinOp::Eq | BinOp::Ne) {
        let eq = match (a, b) {
            (Value::Int(x), Value::Int(y)) => x == y,
            (Value::Arr(x), Value::Arr(y)) => Rc::ptr_eq(x, y),
            _ => return Err((line, "type error")),
        };
        let r = if let BinOp::Eq = op { eq } else { !eq };
        return Ok(Value::Int(r as i64));
    }
    let x = as_int(a, line)?;
    let y = as_int(b, line)?;
    let r = match op {
        BinOp::Add => x.checked_add(y).ok_or((line, "overflow"))?,
        BinOp::Sub => x.checked_sub(y).ok_or((line, "overflow"))?,
        BinOp::Mul => x.checked_mul(y).ok_or((line, "overflow"))?,
        BinOp::Div => {
            if y == 0 {
                return Err((line, "division by zero"));
            }
            x.checked_div(y).ok_or((line, "overflow"))?
        }
        BinOp::Rem => {
            if y == 0 {
                return Err((line, "division by zero"));
            }
            if y == -1 { 0 } else { x % y }
        }
        BinOp::Lt => (x < y) as i64,
        BinOp::Le => (x <= y) as i64,
        BinOp::Gt => (x > y) as i64,
        BinOp::Ge => (x >= y) as i64,
        BinOp::Eq | BinOp::Ne => unreachable!(),
    };
    Ok(Value::Int(r))
}

fn fmt_val(v: &Value, out: &mut String, stack: &mut Vec<*const RefCell<Vec<Value>>>) {
    match v {
        Value::Int(i) => out.push_str(&i.to_string()),
        Value::Arr(r) => {
            stack.push(Rc::as_ptr(r));
            out.push('[');
            {
                let b = r.borrow();
                for (k, e) in b.iter().enumerate() {
                    if k > 0 {
                        out.push_str(", ");
                    }
                    match e {
                        Value::Int(_) => fmt_val(e, out, stack),
                        Value::Arr(r2) => {
                            if stack.contains(&Rc::as_ptr(r2)) {
                                out.push_str("[...]");
                            } else {
                                fmt_val(e, out, stack);
                            }
                        }
                    }
                }
            }
            out.push(']');
            stack.pop();
        }
    }
}

struct Interp<'a> {
    prog: &'a Program,
    frames: Vec<Vec<Vec<(usize, Value)>>>,
    out: String,
}

impl<'a> Interp<'a> {
    fn find(&self, id: usize) -> Option<(usize, usize)> {
        let fr = self.frames.last().unwrap();
        for si in (0..fr.len()).rev() {
            let sc = &fr[si];
            for vi in (0..sc.len()).rev() {
                if sc[vi].0 == id {
                    return Some((si, vi));
                }
            }
        }
        None
    }

    fn lookup(&self, id: usize) -> Option<Value> {
        let (si, vi) = self.find(id)?;
        Some(self.frames.last().unwrap()[si][vi].1.clone())
    }

    fn declare(&mut self, id: usize, v: Value) {
        self.frames.last_mut().unwrap().last_mut().unwrap().push((id, v));
    }

    fn eval(&mut self, e: &'a Expr) -> EResult<Value> {
        match e {
            Expr::Int(v) => Ok(Value::Int(*v)),
            Expr::Var(id, line) => self
                .lookup(*id)
                .ok_or((*line, "undefined variable")),
            Expr::Paren(inner) => self.eval(inner),
            Expr::Bin(op, a, b, line) => {
                let va = self.eval(a)?;
                let vb = self.eval(b)?;
                arith(*op, &va, &vb, *line)
            }
            Expr::And(a, b, line) => {
                let va = self.eval(a)?;
                let ai = as_int(&va, *line)?;
                if ai == 0 {
                    return Ok(Value::Int(0));
                }
                let vb = self.eval(b)?;
                let bi = as_int(&vb, *line)?;
                Ok(Value::Int((bi != 0) as i64))
            }
            Expr::Or(a, b, line) => {
                let va = self.eval(a)?;
                let ai = as_int(&va, *line)?;
                if ai != 0 {
                    return Ok(Value::Int(1));
                }
                let vb = self.eval(b)?;
                let bi = as_int(&vb, *line)?;
                Ok(Value::Int((bi != 0) as i64))
            }
            Expr::Neg(a, line) => {
                let va = self.eval(a)?;
                let v = as_int(&va, *line)?;
                match v.checked_neg() {
                    Some(r) => Ok(Value::Int(r)),
                    None => Err((*line, "overflow")),
                }
            }
            Expr::Not(a, line) => {
                let va = self.eval(a)?;
                let v = as_int(&va, *line)?;
                Ok(Value::Int((v == 0) as i64))
            }
            Expr::Index(a, i, line) => {
                let va = self.eval(a)?;
                let vi = self.eval(i)?;
                index_get(&va, &vi, *line)
            }
            Expr::Call(id, args, line) => self.call(*id, args, *line),
            Expr::ArrayLit(elems) => {
                let mut v = Vec::with_capacity(elems.len());
                for x in elems {
                    v.push(self.eval(x)?);
                }
                Ok(Value::Arr(Rc::new(RefCell::new(v))))
            }
            Expr::NewArray(e, line) => {
                let ve = self.eval(e)?;
                let n = as_int(&ve, *line)?;
                if n < 0 {
                    return Err((*line, "negative size"));
                }
                let v = vec![Value::Int(0); n as usize];
                Ok(Value::Arr(Rc::new(RefCell::new(v))))
            }
            Expr::Len(e, line) => {
                let v = self.eval(e)?;
                match v {
                    Value::Arr(r) => {
                        let n = r.borrow().len() as i64;
                        Ok(Value::Int(n))
                    }
                    _ => Err((*line, "type error")),
                }
            }
        }
    }

    fn call(&mut self, id: usize, args: &'a [Expr], line: usize) -> EResult<Value> {
        let prog: &'a Program = self.prog;
        let def = match prog.funcs.get(&id) {
            Some(d) => d,
            None => return Err((line, "undefined function")),
        };
        if args.len() != def.params.len() {
            return Err((line, "wrong argument count"));
        }
        let mut scope: Vec<(usize, Value)> = Vec::with_capacity(args.len());
        for (p, a) in def.params.iter().zip(args.iter()) {
            let v = self.eval(a)?;
            scope.push((*p, v));
        }
        if self.frames.len() - 1 >= 1000 {
            return Err((line, "stack overflow"));
        }
        self.frames.push(vec![scope]);
        let r = self.exec_stmts(&def.body);
        self.frames.pop();
        match r? {
            Flow::Return(v) => Ok(v),
            _ => Ok(Value::Int(0)),
        }
    }

    fn exec_stmts(&mut self, stmts: &'a [Stmt]) -> EResult<Flow> {
        for s in stmts {
            match self.exec(s)? {
                Flow::Normal => {}
                f => return Ok(f),
            }
        }
        Ok(Flow::Normal)
    }

    fn exec_block(&mut self, stmts: &'a [Stmt]) -> EResult<Flow> {
        self.frames.last_mut().unwrap().push(Vec::new());
        let r = self.exec_stmts(stmts);
        self.frames.last_mut().unwrap().pop();
        r
    }

    fn assign(
        &mut self,
        id: usize,
        line: usize,
        idxs: &'a [(Expr, usize)],
        val: &'a Expr,
    ) -> EResult<Flow> {
        let (si, vi) = self.find(id).ok_or((line, "undefined variable"))?;
        if idxs.is_empty() {
            let v = self.eval(val)?;
            self.frames.last_mut().unwrap()[si][vi].1 = v;
            return Ok(Flow::Normal);
        }
        let k = idxs.len();
        let mut cur = self.frames.last().unwrap()[si][vi].1.clone();
        for j in 0..k - 1 {
            let iv = self.eval(&idxs[j].0)?;
            cur = index_get(&cur, &iv, idxs[j].1)?;
        }
        let iv = self.eval(&idxs[k - 1].0)?;
        let v = self.eval(val)?;
        let bl = idxs[k - 1].1;
        let arr = match &cur {
            Value::Arr(r) => r.clone(),
            _ => return Err((bl, "type error")),
        };
        let i = match iv {
            Value::Int(i) => i,
            _ => return Err((bl, "type error")),
        };
        let mut b = arr.borrow_mut();
        if i < 0 || (i as u64) >= b.len() as u64 {
            return Err((bl, "index out of range"));
        }
        b[i as usize] = v;
        Ok(Flow::Normal)
    }

    fn print_val(&mut self, v: &Value) {
        let mut stack = Vec::new();
        fmt_val(v, &mut self.out, &mut stack);
        self.out.push('\n');
    }

    fn exec(&mut self, s: &'a Stmt) -> EResult<Flow> {
        match s {
            Stmt::Let(id, e) => {
                let v = self.eval(e)?;
                self.declare(*id, v);
                Ok(Flow::Normal)
            }
            Stmt::Assign {
                id,
                line,
                idxs,
                val,
            } => self.assign(*id, *line, idxs, val),
            Stmt::ExprS(e) => {
                self.eval(e)?;
                Ok(Flow::Normal)
            }
            Stmt::Print(e) => {
                let v = self.eval(e)?;
                self.print_val(&v);
                Ok(Flow::Normal)
            }
            Stmt::If {
                cond,
                line,
                then,
                els,
            } => {
                let cv = self.eval(cond)?;
                let c = as_int(&cv, *line)?;
                if c != 0 {
                    self.exec_block(then)
                } else if let Some(b) = els {
                    self.exec_block(b)
                } else {
                    Ok(Flow::Normal)
                }
            }
            Stmt::While { cond, line, body } => {
                loop {
                    let cv = self.eval(cond)?;
                    let c = as_int(&cv, *line)?;
                    if c == 0 {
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
            Stmt::Return(opt) => {
                let v = match opt {
                    Some(e) => self.eval(e)?,
                    None => Value::Int(0),
                };
                Ok(Flow::Return(v))
            }
            Stmt::Block(b) => self.exec_block(b),
        }
    }
}

fn run() {
    let mut src = Vec::new();
    io::stdin().read_to_end(&mut src).unwrap();
    let toks = lex(&src);
    let mut p = Parser {
        toks,
        pos: 0,
        names: HashMap::new(),
        funcs_seen: HashSet::new(),
        loop_depth: 0,
        in_func: false,
        scopes: vec![HashSet::new()],
    };
    let stdout = io::stdout();
    let mut so = stdout.lock();
    match p.parse_program() {
        Err(line) => {
            writeln!(so, "SYNTAX ERROR line {}", line).unwrap();
        }
        Ok(prog) => {
            let mut it = Interp {
                prog: &prog,
                frames: vec![vec![Vec::new()]],
                out: String::new(),
            };
            if let Err((line, kind)) = it.exec_stmts(&prog.top) {
                it.out
                    .push_str(&format!("RUNTIME ERROR line {}: {}\n", line, kind));
            }
            so.write_all(it.out.as_bytes()).unwrap();
        }
    }
    so.flush().unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```