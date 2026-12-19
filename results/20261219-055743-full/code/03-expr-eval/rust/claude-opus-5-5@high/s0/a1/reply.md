This is a recursive-descent parser that checks syntax and evaluates in the same pass.

**Parsing and evaluation**
- There is one function per grammar rule (`expr`, `term`, `unary`, `primary`).
- Spaces and tabs are skipped before every token.
- Unary minus is handled by counting a run of `-` signs, parsing the primary, and negating once if the count is odd. This means 1000 minus signs in a row add no recursion.
- Each line is fully parsed. If anything fails to match, or input remains after the expression, the line prints `ERROR syntax`.

**Division by zero**
- A `/` or `%` with a zero right operand sets a flag and yields 0.
- Evaluation continues afterwards, because a later syntax error must still take priority.
- After a successful parse, the flag decides between `ERROR division by zero` and the value.

**Arithmetic**
- Rust's `/` and `%` on `i64` already truncate toward zero, with the remainder taking the dividend's sign, as required.
- Wrapping operations are used so that bad input can never trigger an overflow panic. The statement guarantees all values stay within ±10^18, which fits in `i64`.
- Literal parsing saturates for the same reason.

**Stack depth**
- Parentheses can nest 1000 deep, so the parser runs on a thread with a 256 MB stack.

**Line handling**
- Input is split on `\n`, and the empty piece after the final newline is dropped.
- A `\r` is treated like any other invalid character, so it produces a syntax error.

```rust
use std::io::{self, Read, Write};

struct P<'a> {
    s: &'a [u8],
    i: usize,
    dz: bool,
}

impl<'a> P<'a> {
    fn ws(&mut self) {
        while self.i < self.s.len() && (self.s[self.i] == b' ' || self.s[self.i] == b'\t') {
            self.i += 1;
        }
    }
    fn peek(&mut self) -> Option<u8> {
        self.ws();
        self.s.get(self.i).copied()
    }
    fn expr(&mut self) -> Option<i64> {
        let mut v = self.term()?;
        loop {
            match self.peek() {
                Some(b'+') => {
                    self.i += 1;
                    let r = self.term()?;
                    v = v.wrapping_add(r);
                }
                Some(b'-') => {
                    self.i += 1;
                    let r = self.term()?;
                    v = v.wrapping_sub(r);
                }
                _ => return Some(v),
            }
        }
    }
    fn term(&mut self) -> Option<i64> {
        let mut v = self.unary()?;
        loop {
            match self.peek() {
                Some(c @ (b'*' | b'/' | b'%')) => {
                    self.i += 1;
                    let r = self.unary()?;
                    v = match c {
                        b'*' => v.wrapping_mul(r),
                        b'/' => {
                            if r == 0 {
                                self.dz = true;
                                0
                            } else {
                                v.wrapping_div(r)
                            }
                        }
                        _ => {
                            if r == 0 {
                                self.dz = true;
                                0
                            } else {
                                v.wrapping_rem(r)
                            }
                        }
                    };
                }
                _ => return Some(v),
            }
        }
    }
    fn unary(&mut self) -> Option<i64> {
        let mut neg = 0usize;
        while self.peek() == Some(b'-') {
            self.i += 1;
            neg += 1;
        }
        let v = self.primary()?;
        Some(if neg % 2 == 1 { v.wrapping_neg() } else { v })
    }
    fn primary(&mut self) -> Option<i64> {
        match self.peek() {
            Some(b'(') => {
                self.i += 1;
                let v = self.expr()?;
                if self.peek() == Some(b')') {
                    self.i += 1;
                    Some(v)
                } else {
                    None
                }
            }
            Some(c) if c.is_ascii_digit() => {
                let mut v: i64 = 0;
                while self.i < self.s.len() && self.s[self.i].is_ascii_digit() {
                    let d = (self.s[self.i] - b'0') as i64;
                    v = v.saturating_mul(10).saturating_add(d);
                    self.i += 1;
                }
                Some(v)
            }
            _ => None,
        }
    }
}

fn run() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let mut lines: Vec<&[u8]> = data.split(|&b| b == b'\n').collect();
    if let Some(l) = lines.last() {
        if l.is_empty() {
            lines.pop();
        }
    }
    let mut out = String::new();
    for line in lines {
        let mut p = P { s: line, i: 0, dz: false };
        let r = p.expr();
        p.ws();
        match r {
            Some(v) if p.i == line.len() => {
                if p.dz {
                    out.push_str("ERROR division by zero\n");
                } else {
                    out.push_str(&v.to_string());
                    out.push('\n');
                }
            }
            _ => out.push_str("ERROR syntax\n"),
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```