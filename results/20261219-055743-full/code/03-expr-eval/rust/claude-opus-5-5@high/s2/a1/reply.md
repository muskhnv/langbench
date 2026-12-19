The program is a recursive-descent parser that computes the value while it parses.

**Parsing**
- Each grammar rule (`expr`, `term`, `unary`, `primary`) is its own function.
- Spaces and tabs are skipped before every token.
- Any other unexpected character is a syntax error, and so is leftover text after the top-level `expr`. That includes `\r`, since the grammar only allows spaces and tabs.

**Division by zero**
- A `/` or `%` with a zero right operand sets a flag and yields `0`. Parsing then continues normally.
- A syntax error found later still takes priority, as the output rules require.
- `wrapping_*` arithmetic is used so the build's overflow checks can never panic. By the problem's guarantee, values stay within ±10^18 anyway.

**Literals**
- Digits are accumulated with saturation, which handles long runs of leading zeros. Literals never exceed 10^18.

**Recursion depth**
- Nesting can reach about 1000 parentheses plus 1000 unary minuses, each costing a few stack frames.
- To be safe, the work runs on a thread with a 512 MB stack.

**Lines**
- Input is split on `\n`, and the empty piece after the final newline is dropped.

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
                _ => return Ok(v),
            }
        }
    }
    fn unary(&mut self) -> Result<i64, ()> {
        if self.peek() == Some(b'-') {
            self.i += 1;
            let v = self.unary()?;
            Ok(v.wrapping_neg())
        } else {
            self.primary()
        }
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
                    let d = (self.s[self.i] - b'0') as i64;
                    v = v.saturating_mul(10).saturating_add(d);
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
    let mut out = String::new();
    let mut lines: Vec<&[u8]> = inp.split(|&b| b == b'\n').collect();
    if let Some(l) = lines.last() {
        if l.is_empty() {
            lines.pop();
        }
    }
    for line in lines {
        let mut p = P { s: line, i: 0, dz: false };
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
        } else if p.dz {
            out.push_str("ERROR division by zero\n");
        } else {
            out.push_str(&r.unwrap().to_string());
            out.push('\n');
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(512 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```