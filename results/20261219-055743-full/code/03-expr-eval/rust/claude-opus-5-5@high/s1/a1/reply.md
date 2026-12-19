Recursive-descent parser over the bytes of each line, with one function per grammar rule (`expr`, `term`, `unary`, `primary`). It evaluates while it parses.

- **Unary minus:** consecutive `-` signs are counted in a loop rather than handled by recursion. The value of the primary is negated if the count is odd, which keeps `-7 / 2` as `(-7) / 2`.
- **Syntax errors:** any mismatch, or leftover characters after the expression, returns an error immediately. A syntax error therefore always takes precedence.
- **Division by zero:** this only sets a flag and yields 0, so parsing continues to the end of the line. A later syntax error still wins.
- **Overflow:** arithmetic uses wrapping operations so overflow checks can never panic. The problem guarantees intermediate values stay within ±10^18 anyway. Rust's `/` and `%` already truncate toward zero with the remainder taking the dividend's sign, as required.
- **Literals:** they are accumulated digit by digit. Every prefix of a literal is at most the literal's value, which is at most 10^18, so `i64` is safe even with many leading zeros.
- **Line handling:** input is split on `\n`, and the empty piece after a final newline is dropped. Only spaces and tabs count as whitespace, so `\r` is treated as a syntax error, following the spec strictly.
- **Stack depth:** the parser runs in a thread with a 256 MB stack, so 1000 levels of nested parentheses cannot overflow it.

```rust
use std::io::{self, Read, Write};

struct P<'a> {
    s: &'a [u8],
    i: usize,
    divz: bool,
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
    fn expr(&mut self) -> Result<i64, ()> {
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
                _ => return Ok(v),
            }
        }
    }
    fn term(&mut self) -> Result<i64, ()> {
        let mut v = self.unary()?;
        loop {
            match self.peek() {
                Some(c) if c == b'*' || c == b'/' || c == b'%' => {
                    self.i += 1;
                    let r = self.unary()?;
                    if c == b'*' {
                        v = v.wrapping_mul(r);
                    } else if r == 0 {
                        self.divz = true;
                        v = 0;
                    } else if c == b'/' {
                        v = v.wrapping_div(r);
                    } else {
                        v = v.wrapping_rem(r);
                    }
                }
                _ => return Ok(v),
            }
        }
    }
    fn unary(&mut self) -> Result<i64, ()> {
        let mut neg = false;
        while self.peek() == Some(b'-') {
            self.i += 1;
            neg = !neg;
        }
        let v = self.primary()?;
        Ok(if neg { v.wrapping_neg() } else { v })
    }
    fn primary(&mut self) -> Result<i64, ()> {
        match self.peek() {
            Some(b'(') => {
                self.i += 1;
                let v = self.expr()?;
                if self.peek() == Some(b')') {
                    self.i += 1;
                    Ok(v)
                } else {
                    Err(())
                }
            }
            Some(c) if c.is_ascii_digit() => {
                let mut v: i64 = 0;
                while self.i < self.s.len() && self.s[self.i].is_ascii_digit() {
                    v = v.wrapping_mul(10).wrapping_add((self.s[self.i] - b'0') as i64);
                    self.i += 1;
                }
                Ok(v)
            }
            _ => Err(()),
        }
    }
}

fn run() {
    let mut inp = Vec::new();
    io::stdin().read_to_end(&mut inp).unwrap();
    let mut lines: Vec<&[u8]> = inp.split(|&b| b == b'\n').collect();
    if let Some(l) = lines.last() {
        if l.is_empty() {
            lines.pop();
        }
    }
    let mut out = String::new();
    for line in lines {
        let mut p = P { s: line, i: 0, divz: false };
        let r = p.expr();
        let ok = match r {
            Ok(_) => {
                p.ws();
                p.i == line.len()
            }
            Err(_) => false,
        };
        if !ok {
            out.push_str("ERROR syntax\n");
        } else if p.divz {
            out.push_str("ERROR division by zero\n");
        } else {
            out.push_str(&r.unwrap().to_string());
            out.push('\n');
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}

fn main() {
    let t = std::thread::Builder::new()
        .stack_size(256 << 20)
        .spawn(run)
        .unwrap();
    t.join().unwrap();
}
```