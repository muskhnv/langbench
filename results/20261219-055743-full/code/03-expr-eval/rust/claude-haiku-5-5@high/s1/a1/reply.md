This is a recursive-descent parser. It evaluates in `i128` so the intermediate values stay in range, and it checks the whole line for syntax before reporting division by zero. Each `/` or `%` with a zero right operand just sets a flag and substitutes 0, so the rest of the expression is still evaluated. Parsing runs on a thread with a large stack to handle deep nesting. I haven't compiled or run it.

```rust
use std::io::{self, Read, Write};

struct Parser<'a> {
    b: &'a [u8],
    pos: usize,
    dz: bool,
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        if self.pos < self.b.len() {
            Some(self.b[self.pos])
        } else {
            None
        }
    }

    fn skip_ws(&mut self) {
        while let Some(c) = self.peek() {
            if c == b' ' || c == b'\t' {
                self.pos += 1;
            } else {
                break;
            }
        }
    }

    fn top(&mut self) -> Option<i128> {
        let v = self.expr()?;
        self.skip_ws();
        if self.pos != self.b.len() {
            return None;
        }
        Some(v)
    }

    fn expr(&mut self) -> Option<i128> {
        let mut v = self.term()?;
        loop {
            self.skip_ws();
            match self.peek() {
                Some(b'+') => {
                    self.pos += 1;
                    let r = self.term()?;
                    v = v.wrapping_add(r);
                }
                Some(b'-') => {
                    self.pos += 1;
                    let r = self.term()?;
                    v = v.wrapping_sub(r);
                }
                _ => break,
            }
        }
        Some(v)
    }

    fn term(&mut self) -> Option<i128> {
        let mut v = self.unary()?;
        loop {
            self.skip_ws();
            match self.peek() {
                Some(b'*') => {
                    self.pos += 1;
                    let r = self.unary()?;
                    v = v.wrapping_mul(r);
                }
                Some(b'/') => {
                    self.pos += 1;
                    let r = self.unary()?;
                    if r == 0 {
                        self.dz = true;
                        v = 0;
                    } else {
                        v = v.wrapping_div(r);
                    }
                }
                Some(b'%') => {
                    self.pos += 1;
                    let r = self.unary()?;
                    if r == 0 {
                        self.dz = true;
                        v = 0;
                    } else {
                        v = v.wrapping_rem(r);
                    }
                }
                _ => break,
            }
        }
        Some(v)
    }

    fn unary(&mut self) -> Option<i128> {
        self.skip_ws();
        if self.peek() == Some(b'-') {
            self.pos += 1;
            let v = self.unary()?;
            return Some(v.wrapping_neg());
        }
        self.primary()
    }

    fn primary(&mut self) -> Option<i128> {
        self.skip_ws();
        match self.peek() {
            Some(c) if c.is_ascii_digit() => {
                let mut v: i128 = 0;
                while let Some(d) = self.peek() {
                    if d.is_ascii_digit() {
                        v = v.wrapping_mul(10).wrapping_add((d - b'0') as i128);
                        self.pos += 1;
                    } else {
                        break;
                    }
                }
                Some(v)
            }
            Some(b'(') => {
                self.pos += 1;
                let v = self.expr()?;
                self.skip_ws();
                if self.peek() == Some(b')') {
                    self.pos += 1;
                    Some(v)
                } else {
                    None
                }
            }
            _ => None,
        }
    }
}

fn run() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut out = String::new();
    for line in input.split_terminator('\n') {
        let mut p = Parser {
            b: line.as_bytes(),
            pos: 0,
            dz: false,
        };
        match p.top() {
            None => out.push_str("ERROR syntax\n"),
            Some(v) => {
                if p.dz {
                    out.push_str("ERROR division by zero\n");
                } else {
                    out.push_str(&v.to_string());
                    out.push('\n');
                }
            }
        }
    }
    let stdout = io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(1 << 28)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```