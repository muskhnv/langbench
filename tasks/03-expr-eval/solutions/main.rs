use std::io::{self, Read, Write};

#[derive(Clone, Copy, PartialEq)]
enum Tok {
    Num(i64),
    Op(u8),
}

struct SyntaxError;

fn tokenize(line: &[u8]) -> Result<Vec<Tok>, SyntaxError> {
    let mut toks = Vec::new();
    let mut i = 0;
    while i < line.len() {
        let c = line[i];
        match c {
            b' ' | b'\t' => i += 1,
            b'0'..=b'9' => {
                let mut v: i64 = 0;
                while i < line.len() && line[i].is_ascii_digit() {
                    // Literals are at most 10^18, so this never overflows.
                    v = v * 10 + i64::from(line[i] - b'0');
                    i += 1;
                }
                toks.push(Tok::Num(v));
            }
            b'+' | b'-' | b'*' | b'/' | b'%' | b'(' | b')' => {
                toks.push(Tok::Op(c));
                i += 1;
            }
            _ => return Err(SyntaxError),
        }
    }
    Ok(toks)
}

/// Recursive-descent parser that evaluates while parsing.
/// A zero divisor yields 0 and sets `div_zero`; evaluation continues so that
/// a later syntax error still takes precedence.
struct Parser {
    toks: Vec<Tok>,
    pos: usize,
    div_zero: bool,
}

impl Parser {
    fn peek(&self) -> Option<Tok> {
        self.toks.get(self.pos).copied()
    }

    fn peek_op(&self) -> Option<u8> {
        match self.peek() {
            Some(Tok::Op(c)) => Some(c),
            _ => None,
        }
    }

    fn expr(&mut self) -> Result<i64, SyntaxError> {
        let mut acc = self.term()?;
        while let Some(op @ (b'+' | b'-')) = self.peek_op() {
            self.pos += 1;
            let rhs = self.term()?;
            acc = if op == b'+' { acc + rhs } else { acc - rhs };
        }
        Ok(acc)
    }

    fn term(&mut self) -> Result<i64, SyntaxError> {
        let mut acc = self.unary()?;
        while let Some(op @ (b'*' | b'/' | b'%')) = self.peek_op() {
            self.pos += 1;
            let rhs = self.unary()?;
            acc = match op {
                b'*' => acc * rhs,
                _ if rhs == 0 => {
                    self.div_zero = true;
                    0
                }
                b'/' => acc / rhs,
                _ => acc % rhs,
            };
        }
        Ok(acc)
    }

    fn unary(&mut self) -> Result<i64, SyntaxError> {
        let mut negate = false;
        while self.peek_op() == Some(b'-') {
            self.pos += 1;
            negate = !negate;
        }
        let v = self.primary()?;
        Ok(if negate { -v } else { v })
    }

    fn primary(&mut self) -> Result<i64, SyntaxError> {
        let tok = self.peek().ok_or(SyntaxError)?;
        self.pos += 1;
        match tok {
            Tok::Num(v) => Ok(v),
            Tok::Op(b'(') => {
                let v = self.expr()?;
                if self.peek() != Some(Tok::Op(b')')) {
                    return Err(SyntaxError);
                }
                self.pos += 1;
                Ok(v)
            }
            Tok::Op(_) => Err(SyntaxError),
        }
    }
}

fn evaluate(line: &[u8]) -> String {
    let Ok(toks) = tokenize(line) else {
        return "ERROR syntax".to_string();
    };
    let mut p = Parser {
        toks,
        pos: 0,
        div_zero: false,
    };
    match p.expr() {
        Ok(_) if p.pos != p.toks.len() => "ERROR syntax".to_string(),
        Err(SyntaxError) => "ERROR syntax".to_string(),
        Ok(_) if p.div_zero => "ERROR division by zero".to_string(),
        Ok(v) => v.to_string(),
    }
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let body = data.strip_suffix(b"\n").unwrap_or(&data);
    let mut out = String::new();
    if !data.is_empty() {
        for line in body.split(|&b| b == b'\n') {
            out.push_str(&evaluate(line));
            out.push('\n');
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
