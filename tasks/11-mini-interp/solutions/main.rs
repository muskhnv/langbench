//! Mini interpreter: a lexer, a recursive-descent parser that also enforces the
//! static rules, and a tree-walking evaluator.

use std::cell::{Cell, RefCell};
use std::collections::HashMap;
use std::fmt::Write as _;
use std::io::{self, Read, Write};
use std::rc::Rc;

const MAX_CALLS: usize = 1000;
const STACK_SIZE: usize = 256 << 20; // deep recursion needs a big native stack

// ---------------- Lexer ----------------

#[derive(Clone, Copy, PartialEq, Eq)]
enum Tok {
    End,
    Int(i64),
    Ident(usize), // interned name id
    Invalid,
    Fn,
    Let,
    If,
    Else,
    While,
    Break,
    Continue,
    Return,
    Print,
    Array,
    Len,
    Plus,
    Minus,
    Star,
    Slash,
    Percent,
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
    And,
    Or,
    Not,
    Assign,
    LParen,
    RParen,
    LBracket,
    RBracket,
    LBrace,
    RBrace,
    Comma,
    Semi,
}

#[derive(Clone, Copy)]
struct Token {
    tok: Tok,
    line: usize,
}

fn keyword(word: &[u8]) -> Option<Tok> {
    Some(match word {
        b"fn" => Tok::Fn,
        b"let" => Tok::Let,
        b"if" => Tok::If,
        b"else" => Tok::Else,
        b"while" => Tok::While,
        b"break" => Tok::Break,
        b"continue" => Tok::Continue,
        b"return" => Tok::Return,
        b"print" => Tok::Print,
        b"array" => Tok::Array,
        b"len" => Tok::Len,
        _ => return None,
    })
}

/// Returns the operator at the start of `s` and its width (longest match first).
fn operator(s: &[u8]) -> (Tok, usize) {
    let two = match s {
        [b'=', b'=', ..] => Some(Tok::Eq),
        [b'!', b'=', ..] => Some(Tok::Ne),
        [b'<', b'=', ..] => Some(Tok::Le),
        [b'>', b'=', ..] => Some(Tok::Ge),
        [b'&', b'&', ..] => Some(Tok::And),
        [b'|', b'|', ..] => Some(Tok::Or),
        _ => None,
    };
    if let Some(t) = two {
        return (t, 2);
    }
    let t = match s[0] {
        b'+' => Tok::Plus,
        b'-' => Tok::Minus,
        b'*' => Tok::Star,
        b'/' => Tok::Slash,
        b'%' => Tok::Percent,
        b'<' => Tok::Lt,
        b'>' => Tok::Gt,
        b'!' => Tok::Not,
        b'=' => Tok::Assign,
        b'(' => Tok::LParen,
        b')' => Tok::RParen,
        b'[' => Tok::LBracket,
        b']' => Tok::RBracket,
        b'{' => Tok::LBrace,
        b'}' => Tok::RBrace,
        b',' => Tok::Comma,
        b';' => Tok::Semi,
        _ => Tok::Invalid,
    };
    (t, 1)
}

fn is_ident_char(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_'
}

/// Returns the tokens and the number of distinct identifiers. The final `End`
/// token carries the line of the last real token, where a premature end of the
/// program is reported.
fn lex(src: &[u8]) -> (Vec<Token>, usize) {
    let mut toks = Vec::new();
    let mut names: HashMap<&[u8], usize> = HashMap::new();
    let mut line = 1;
    let mut i = 0;
    while i < src.len() {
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
            while i < src.len() && src[i] != b'\n' {
                i += 1;
            }
            continue;
        }
        let start = i;
        let tok = if c.is_ascii_digit() {
            while i < src.len() && src[i].is_ascii_digit() {
                i += 1;
            }
            let digits = &src[start..i];
            let value = digits
                .iter()
                .try_fold(0i64, |v, &d| v.checked_mul(10)?.checked_add(i64::from(d - b'0')));
            value.map_or(Tok::Invalid, Tok::Int)
        } else if c.is_ascii_alphabetic() || c == b'_' {
            while i < src.len() && is_ident_char(src[i]) {
                i += 1;
            }
            let word = &src[start..i];
            keyword(word).unwrap_or_else(|| {
                let next_id = names.len();
                Tok::Ident(*names.entry(word).or_insert(next_id))
            })
        } else {
            let (tok, width) = operator(&src[i..]);
            i += width;
            tok
        };
        toks.push(Token { tok, line });
    }
    let end_line = toks.last().map_or(1, |t| t.line);
    toks.push(Token { tok: Tok::End, line: end_line });
    (toks, names.len())
}

// ---------------- AST ----------------

#[derive(Clone, Copy)]
enum BinOp {
    Add,
    Sub,
    Mul,
    Div,
    Rem,
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
}

enum ExprKind {
    Int(i64),
    Var(usize),
    Call(usize, Vec<Expr>),
    NewArray(Box<Expr>),
    Len(Box<Expr>),
    List(Vec<Expr>),
    Index(Box<Expr>, Box<Expr>),
    Neg(Box<Expr>),
    Not(Box<Expr>),
    Binary(BinOp, Box<Expr>, Box<Expr>),
    And(Box<Expr>, Box<Expr>),
    Or(Box<Expr>, Box<Expr>),
}

struct Expr {
    kind: ExprKind,
    line: usize, // line of the token the expression's errors are reported at
}

enum Stmt {
    Let(usize, Expr),
    /// The target is a `Var`, or a chain of `Index` over a `Var`.
    Assign(Expr, Expr),
    Expr(Expr),
    Print(Expr),
    If {
        line: usize,
        cond: Expr,
        then: Vec<Stmt>,
        orelse: Vec<Stmt>,
    },
    While {
        line: usize,
        cond: Expr,
        body: Vec<Stmt>,
    },
    Break,
    Continue,
    Return(Option<Expr>),
    Block(Vec<Stmt>),
}

struct Func {
    params: Vec<usize>,
    body: Vec<Stmt>,
}

// ---------------- Parser ----------------

/// The index of the error token.
struct SyntaxError(usize);

type PResult<T> = Result<T, SyntaxError>;

struct Parser<'t> {
    toks: &'t [Token],
    pos: usize,
    funcs: Vec<Option<Func>>, // indexed by name id
    loop_depth: usize,
    in_function: bool,
    declared: Vec<usize>, // names declared in the open blocks
    scope_start: usize,   // where the innermost block's names start in `declared`
}

fn bin(op: BinOp, a: Expr, b: Expr, line: usize) -> Expr {
    Expr { kind: ExprKind::Binary(op, Box::new(a), Box::new(b)), line }
}

fn is_target(mut e: &Expr) -> bool {
    while let ExprKind::Index(a, _) = &e.kind {
        e = a;
    }
    matches!(e.kind, ExprKind::Var(_))
}

impl Parser<'_> {
    fn peek(&self) -> Tok {
        self.toks[self.pos].tok
    }

    fn line(&self) -> usize {
        self.toks[self.pos].line
    }

    fn fail<T>(&self) -> PResult<T> {
        Err(SyntaxError(self.pos))
    }

    fn accept(&mut self, t: Tok) -> bool {
        let found = self.peek() == t;
        if found {
            self.pos += 1;
        }
        found
    }

    fn expect(&mut self, t: Tok) -> PResult<()> {
        if self.accept(t) { Ok(()) } else { self.fail() }
    }

    /// Returns the identifier's name id and token index.
    fn expect_ident(&mut self) -> PResult<(usize, usize)> {
        match self.peek() {
            Tok::Ident(name) => {
                self.pos += 1;
                Ok((name, self.pos - 1))
            }
            _ => self.fail(),
        }
    }

    fn open_scope(&mut self) -> usize {
        std::mem::replace(&mut self.scope_start, self.declared.len())
    }

    fn close_scope(&mut self, saved: usize) {
        self.declared.truncate(self.scope_start);
        self.scope_start = saved;
    }

    /// Declares a name in the innermost scope (static rules 4 and 5); `at` is its token.
    fn declare(&mut self, (name, at): (usize, usize)) -> PResult<usize> {
        if self.declared[self.scope_start..].contains(&name) {
            return Err(SyntaxError(at));
        }
        self.declared.push(name);
        Ok(name)
    }

    fn program(&mut self) -> PResult<Vec<Stmt>> {
        let mut top = Vec::new();
        while self.peek() != Tok::End {
            if self.peek() == Tok::Fn {
                self.function()?;
            } else {
                top.push(self.statement()?);
            }
        }
        Ok(top)
    }

    fn function(&mut self) -> PResult<()> {
        self.pos += 1; // fn
        let (name, at) = self.expect_ident()?;
        if self.funcs[name].is_some() {
            return Err(SyntaxError(at));
        }
        self.expect(Tok::LParen)?;
        let saved = self.open_scope(); // the parameters belong to the body's scope
        let mut params = Vec::new();
        if !self.accept(Tok::RParen) {
            loop {
                let param = self.expect_ident()?;
                params.push(self.declare(param)?);
                if !self.accept(Tok::Comma) {
                    break;
                }
            }
            self.expect(Tok::RParen)?;
        }
        self.in_function = true;
        let body = self.block_body()?;
        self.in_function = false;
        self.close_scope(saved);
        self.funcs[name] = Some(Func { params, body });
        Ok(())
    }

    /// Parses "{ statements }" without opening a scope.
    fn block_body(&mut self) -> PResult<Vec<Stmt>> {
        self.expect(Tok::LBrace)?;
        let mut body = Vec::new();
        while !self.accept(Tok::RBrace) {
            body.push(self.statement()?);
        }
        Ok(body)
    }

    fn block(&mut self) -> PResult<Vec<Stmt>> {
        let saved = self.open_scope();
        let body = self.block_body()?;
        self.close_scope(saved);
        Ok(body)
    }

    fn if_statement(&mut self) -> PResult<Stmt> {
        let line = self.line();
        self.pos += 1; // if
        self.expect(Tok::LParen)?;
        let cond = self.expr()?;
        self.expect(Tok::RParen)?;
        let then = self.block()?;
        let mut orelse = Vec::new();
        if self.accept(Tok::Else) {
            if self.peek() == Tok::If {
                orelse.push(self.if_statement()?);
            } else {
                orelse = self.block()?;
            }
        }
        Ok(Stmt::If { line, cond, then, orelse })
    }

    fn statement(&mut self) -> PResult<Stmt> {
        let Token { tok, line } = self.toks[self.pos];
        let s = match tok {
            Tok::Let => {
                self.pos += 1;
                let ident = self.expect_ident()?;
                let name = self.declare(ident)?;
                self.expect(Tok::Assign)?;
                Stmt::Let(name, self.expr()?)
            }
            Tok::Print => {
                self.pos += 1;
                Stmt::Print(self.expr()?)
            }
            Tok::If => return self.if_statement(),
            Tok::While => {
                self.pos += 1;
                self.expect(Tok::LParen)?;
                let cond = self.expr()?;
                self.expect(Tok::RParen)?;
                self.loop_depth += 1;
                let body = self.block()?;
                self.loop_depth -= 1;
                return Ok(Stmt::While { line, cond, body });
            }
            Tok::Break | Tok::Continue => {
                if self.loop_depth == 0 {
                    return self.fail();
                }
                self.pos += 1;
                if tok == Tok::Break { Stmt::Break } else { Stmt::Continue }
            }
            Tok::Return => {
                if !self.in_function {
                    return self.fail();
                }
                self.pos += 1;
                Stmt::Return(if self.peek() == Tok::Semi { None } else { Some(self.expr()?) })
            }
            Tok::LBrace => return Ok(Stmt::Block(self.block()?)),
            _ => {
                let e = self.expr()?;
                if matches!(tok, Tok::Ident(_)) && self.peek() == Tok::Assign && is_target(&e) {
                    self.pos += 1;
                    Stmt::Assign(e, self.expr()?)
                } else {
                    Stmt::Expr(e)
                }
            }
        };
        self.expect(Tok::Semi)?;
        Ok(s)
    }

    fn expr(&mut self) -> PResult<Expr> {
        let mut e = self.and()?;
        while self.peek() == Tok::Or {
            let line = self.line();
            self.pos += 1;
            let r = self.and()?;
            e = Expr { kind: ExprKind::Or(Box::new(e), Box::new(r)), line };
        }
        Ok(e)
    }

    fn and(&mut self) -> PResult<Expr> {
        let mut e = self.equality()?;
        while self.peek() == Tok::And {
            let line = self.line();
            self.pos += 1;
            let r = self.equality()?;
            e = Expr { kind: ExprKind::And(Box::new(e), Box::new(r)), line };
        }
        Ok(e)
    }

    // Comparisons do not chain: at most one operator per level.
    fn equality(&mut self) -> PResult<Expr> {
        let e = self.relation()?;
        let op = match self.peek() {
            Tok::Eq => BinOp::Eq,
            Tok::Ne => BinOp::Ne,
            _ => return Ok(e),
        };
        let line = self.line();
        self.pos += 1;
        Ok(bin(op, e, self.relation()?, line))
    }

    fn relation(&mut self) -> PResult<Expr> {
        let e = self.sum()?;
        let op = match self.peek() {
            Tok::Lt => BinOp::Lt,
            Tok::Le => BinOp::Le,
            Tok::Gt => BinOp::Gt,
            Tok::Ge => BinOp::Ge,
            _ => return Ok(e),
        };
        let line = self.line();
        self.pos += 1;
        Ok(bin(op, e, self.sum()?, line))
    }

    fn sum(&mut self) -> PResult<Expr> {
        let mut e = self.product()?;
        loop {
            let op = match self.peek() {
                Tok::Plus => BinOp::Add,
                Tok::Minus => BinOp::Sub,
                _ => return Ok(e),
            };
            let line = self.line();
            self.pos += 1;
            e = bin(op, e, self.product()?, line);
        }
    }

    fn product(&mut self) -> PResult<Expr> {
        let mut e = self.unary()?;
        loop {
            let op = match self.peek() {
                Tok::Star => BinOp::Mul,
                Tok::Slash => BinOp::Div,
                Tok::Percent => BinOp::Rem,
                _ => return Ok(e),
            };
            let line = self.line();
            self.pos += 1;
            e = bin(op, e, self.unary()?, line);
        }
    }

    fn unary(&mut self) -> PResult<Expr> {
        let tok = self.peek();
        if tok != Tok::Minus && tok != Tok::Not {
            return self.postfix();
        }
        let line = self.line();
        self.pos += 1;
        let a = Box::new(self.unary()?);
        let kind = if tok == Tok::Minus { ExprKind::Neg(a) } else { ExprKind::Not(a) };
        Ok(Expr { kind, line })
    }

    fn postfix(&mut self) -> PResult<Expr> {
        let mut e = self.primary()?;
        while self.peek() == Tok::LBracket {
            let line = self.line();
            self.pos += 1;
            let index = self.expr()?;
            self.expect(Tok::RBracket)?;
            e = Expr { kind: ExprKind::Index(Box::new(e), Box::new(index)), line };
        }
        Ok(e)
    }

    /// Parses `[ args ] close`.
    fn items(&mut self, close: Tok) -> PResult<Vec<Expr>> {
        let mut items = Vec::new();
        if self.accept(close) {
            return Ok(items);
        }
        loop {
            items.push(self.expr()?);
            if !self.accept(Tok::Comma) {
                break;
            }
        }
        self.expect(close)?;
        Ok(items)
    }

    fn primary(&mut self) -> PResult<Expr> {
        let Token { tok, line } = self.toks[self.pos];
        let kind = match tok {
            Tok::Int(v) => {
                self.pos += 1;
                ExprKind::Int(v)
            }
            Tok::Ident(name) => {
                self.pos += 1;
                if self.accept(Tok::LParen) {
                    ExprKind::Call(name, self.items(Tok::RParen)?)
                } else {
                    ExprKind::Var(name)
                }
            }
            Tok::Array | Tok::Len => {
                self.pos += 1;
                self.expect(Tok::LParen)?;
                let a = Box::new(self.expr()?);
                self.expect(Tok::RParen)?;
                if tok == Tok::Array { ExprKind::NewArray(a) } else { ExprKind::Len(a) }
            }
            Tok::LParen => {
                self.pos += 1;
                let e = self.expr()?;
                self.expect(Tok::RParen)?;
                return Ok(e);
            }
            Tok::LBracket => {
                self.pos += 1;
                ExprKind::List(self.items(Tok::RBracket)?)
            }
            _ => return self.fail(),
        };
        Ok(Expr { kind, line })
    }
}

// ---------------- Runtime ----------------

struct Array {
    items: RefCell<Vec<Value>>,
    printing: Cell<bool>, // set while print is inside this array
}

#[derive(Clone)]
enum Value {
    Int(i64),
    Arr(Rc<Array>),
}

fn new_array(items: Vec<Value>) -> Value {
    Value::Arr(Rc::new(Array { items: RefCell::new(items), printing: Cell::new(false) }))
}

struct RuntimeError {
    line: usize,
    kind: &'static str,
}

type RResult<T> = Result<T, RuntimeError>;

fn fail<T>(line: usize, kind: &'static str) -> RResult<T> {
    Err(RuntimeError { line, kind })
}

fn as_int(v: Value, line: usize) -> RResult<i64> {
    match v {
        Value::Int(n) => Ok(n),
        Value::Arr(_) => fail(line, "type error"),
    }
}

fn boolean(b: bool) -> Value {
    Value::Int(i64::from(b))
}

/// Checks an indexing operation and returns the array and the position.
fn element<'v>(arr: &'v Value, index: &Value, line: usize) -> RResult<(&'v Array, usize)> {
    let (Value::Arr(a), Value::Int(i)) = (arr, index) else {
        return fail(line, "type error");
    };
    match usize::try_from(*i) {
        Ok(i) if i < a.items.borrow().len() => Ok((a.as_ref(), i)),
        _ => fail(line, "index out of range"),
    }
}

fn binary(op: BinOp, a: Value, b: Value, line: usize) -> RResult<Value> {
    if let BinOp::Eq | BinOp::Ne = op {
        let equal = match (&a, &b) {
            (Value::Int(x), Value::Int(y)) => x == y,
            (Value::Arr(x), Value::Arr(y)) => Rc::ptr_eq(x, y),
            _ => return fail(line, "type error"),
        };
        return Ok(boolean(equal == matches!(op, BinOp::Eq)));
    }
    let (x, y) = (as_int(a, line)?, as_int(b, line)?);
    let checked = |r: Option<i64>| r.map(Value::Int).ok_or(RuntimeError { line, kind: "overflow" });
    match op {
        BinOp::Add => checked(x.checked_add(y)),
        BinOp::Sub => checked(x.checked_sub(y)),
        BinOp::Mul => checked(x.checked_mul(y)),
        BinOp::Div | BinOp::Rem if y == 0 => fail(line, "division by zero"),
        BinOp::Div => checked(x.checked_div(y)),
        BinOp::Rem => Ok(Value::Int(x.wrapping_rem(y))), // i64::MIN % -1 is 0
        BinOp::Lt => Ok(boolean(x < y)),
        BinOp::Le => Ok(boolean(x <= y)),
        BinOp::Gt => Ok(boolean(x > y)),
        BinOp::Ge => Ok(boolean(x >= y)),
        BinOp::Eq | BinOp::Ne => unreachable!(),
    }
}

enum Flow {
    Normal,
    Break,
    Continue,
    Return(Value),
}

const HIDDEN: usize = usize::MAX; // name of an argument slot before the call starts

struct Interp<'p> {
    funcs: &'p [Option<Func>],
    vars: Vec<(usize, Value)>, // all variables of all active calls
    frame_base: usize,         // where the current call's variables start
    depth: usize,
    out: String,
}

impl Interp<'_> {
    /// Returns the slot of a variable of the current call.
    fn find_var(&self, name: usize, line: usize) -> RResult<usize> {
        match self.vars[self.frame_base..].iter().rposition(|&(n, _)| n == name) {
            Some(i) => Ok(self.frame_base + i),
            None => fail(line, "undefined variable"),
        }
    }

    fn call(&mut self, name: usize, args: &[Expr], line: usize) -> RResult<Value> {
        let funcs = self.funcs;
        let Some(f) = &funcs[name] else {
            return fail(line, "undefined function");
        };
        if f.params.len() != args.len() {
            return fail(line, "wrong argument count");
        }
        let first = self.vars.len();
        for arg in args {
            let v = self.eval(arg)?;
            self.vars.push((HIDDEN, v));
        }
        if self.depth == MAX_CALLS {
            return fail(line, "stack overflow");
        }
        for (slot, &param) in self.vars[first..].iter_mut().zip(&f.params) {
            slot.0 = param;
        }
        let saved_base = std::mem::replace(&mut self.frame_base, first);
        self.depth += 1;
        let flow = self.exec_list(&f.body)?;
        self.depth -= 1;
        self.frame_base = saved_base;
        self.vars.truncate(first);
        Ok(match flow {
            Flow::Return(v) => v,
            _ => Value::Int(0),
        })
    }

    fn eval(&mut self, e: &Expr) -> RResult<Value> {
        let line = e.line;
        Ok(match &e.kind {
            ExprKind::Int(v) => Value::Int(*v),
            ExprKind::Var(name) => {
                let slot = self.find_var(*name, line)?;
                self.vars[slot].1.clone()
            }
            ExprKind::Call(name, args) => self.call(*name, args, line)?,
            ExprKind::NewArray(a) => {
                let n = as_int(self.eval(a)?, line)?;
                let Ok(n) = usize::try_from(n) else {
                    return fail(line, "negative size");
                };
                new_array(vec![Value::Int(0); n])
            }
            ExprKind::Len(a) => match self.eval(a)? {
                Value::Arr(arr) => Value::Int(arr.items.borrow().len() as i64),
                Value::Int(_) => return fail(line, "type error"),
            },
            ExprKind::List(items) => {
                let mut values = Vec::with_capacity(items.len());
                for item in items {
                    values.push(self.eval(item)?);
                }
                new_array(values)
            }
            ExprKind::Index(a, i) => {
                let arr = self.eval(a)?;
                let index = self.eval(i)?;
                let (arr, i) = element(&arr, &index, line)?;
                arr.items.borrow()[i].clone()
            }
            ExprKind::Neg(a) => {
                let x = as_int(self.eval(a)?, line)?;
                match x.checked_neg() {
                    Some(r) => Value::Int(r),
                    None => return fail(line, "overflow"),
                }
            }
            ExprKind::Not(a) => boolean(as_int(self.eval(a)?, line)? == 0),
            ExprKind::And(a, b) => {
                if as_int(self.eval(a)?, line)? == 0 {
                    Value::Int(0)
                } else {
                    boolean(as_int(self.eval(b)?, line)? != 0)
                }
            }
            ExprKind::Or(a, b) => {
                if as_int(self.eval(a)?, line)? != 0 {
                    Value::Int(1)
                } else {
                    boolean(as_int(self.eval(b)?, line)? != 0)
                }
            }
            ExprKind::Binary(op, a, b) => {
                let x = self.eval(a)?;
                let y = self.eval(b)?;
                binary(*op, x, y, line)?
            }
        })
    }

    fn print(&mut self, v: &Value) {
        let arr = match v {
            Value::Int(n) => {
                write!(self.out, "{n}").unwrap();
                return;
            }
            Value::Arr(arr) => arr,
        };
        arr.printing.set(true);
        self.out.push('[');
        for (i, item) in arr.items.borrow().iter().enumerate() {
            if i > 0 {
                self.out.push_str(", ");
            }
            match item {
                Value::Arr(inner) if inner.printing.get() => self.out.push_str("[...]"),
                _ => self.print(item),
            }
        }
        self.out.push(']');
        arr.printing.set(false);
    }

    /// Runs a block in a fresh scope: its variables vanish when it ends.
    fn exec_block(&mut self, body: &[Stmt]) -> RResult<Flow> {
        let mark = self.vars.len();
        let flow = self.exec_list(body)?;
        self.vars.truncate(mark);
        Ok(flow)
    }

    fn exec_list(&mut self, body: &[Stmt]) -> RResult<Flow> {
        for s in body {
            let flow = self.exec(s)?;
            if !matches!(flow, Flow::Normal) {
                return Ok(flow);
            }
        }
        Ok(Flow::Normal)
    }

    fn exec(&mut self, s: &Stmt) -> RResult<Flow> {
        match s {
            Stmt::Let(name, e) => {
                let v = self.eval(e)?;
                self.vars.push((*name, v));
            }
            Stmt::Assign(target, e) => match &target.kind {
                ExprKind::Var(name) => {
                    let slot = self.find_var(*name, target.line)?;
                    let v = self.eval(e)?;
                    self.vars[slot].1 = v;
                }
                ExprKind::Index(a, i) => {
                    // Evaluating `a` finds the variable and applies all indexes but the last.
                    let arr = self.eval(a)?;
                    let index = self.eval(i)?;
                    let v = self.eval(e)?;
                    let (arr, i) = element(&arr, &index, target.line)?;
                    arr.items.borrow_mut()[i] = v;
                }
                _ => unreachable!("the parser only accepts variables and indexes as targets"),
            },
            Stmt::Expr(e) => {
                self.eval(e)?;
            }
            Stmt::Print(e) => {
                let v = self.eval(e)?;
                self.print(&v);
                self.out.push('\n');
            }
            Stmt::If { line, cond, then, orelse } => {
                let branch = if as_int(self.eval(cond)?, *line)? != 0 { then } else { orelse };
                return self.exec_block(branch);
            }
            Stmt::While { line, cond, body } => {
                while as_int(self.eval(cond)?, *line)? != 0 {
                    match self.exec_block(body)? {
                        Flow::Break => break,
                        flow @ Flow::Return(_) => return Ok(flow),
                        Flow::Normal | Flow::Continue => {}
                    }
                }
            }
            Stmt::Break => return Ok(Flow::Break),
            Stmt::Continue => return Ok(Flow::Continue),
            Stmt::Return(e) => {
                let v = match e {
                    Some(e) => self.eval(e)?,
                    None => Value::Int(0),
                };
                return Ok(Flow::Return(v));
            }
            Stmt::Block(body) => return self.exec_block(body),
        }
        Ok(Flow::Normal)
    }
}

fn run(src: &[u8]) -> String {
    let (toks, nnames) = lex(src);
    let mut parser = Parser {
        toks: &toks,
        pos: 0,
        funcs: (0..nnames).map(|_| None).collect(),
        loop_depth: 0,
        in_function: false,
        declared: Vec::new(),
        scope_start: 0,
    };
    let program = match parser.program() {
        Ok(program) => program,
        Err(SyntaxError(pos)) => return format!("SYNTAX ERROR line {}\n", toks[pos].line),
    };
    let mut interp = Interp {
        funcs: &parser.funcs,
        vars: Vec::new(),
        frame_base: 0,
        depth: 0,
        out: String::new(),
    };
    if let Err(e) = interp.exec_list(&program) {
        writeln!(interp.out, "RUNTIME ERROR line {}: {}", e.line, e.kind).unwrap();
    }
    interp.out
}

fn main() {
    let mut src = Vec::new();
    io::stdin().read_to_end(&mut src).unwrap();
    let out = std::thread::Builder::new()
        .stack_size(STACK_SIZE)
        .spawn(move || run(&src))
        .unwrap()
        .join()
        .unwrap();
    io::stdout().write_all(out.as_bytes()).unwrap();
}
