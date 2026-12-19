The evaluator is a recursive-descent parser that evaluates while it parses, using `i128` so intermediate values cannot overflow. Division by zero sets a flag and yields 0, so parsing continues; a syntax error takes priority over the flag. The work runs on a thread with a large stack to cover deep nesting.

```rust
use std::io::{Read, Write};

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

    fn peek(&self) -> Option<u8> {
        if self.i < self.s.len() {
            Some(self.s[self.i])
        } else {
            None
        }
    }

    fn expr(&mut self) -> Option<i128> {
        let mut v = self.term()?;
        loop {
            self.ws();
            match self.peek() {
                Some(b'+') => {
                    self.i += 1;
                    let r = self.term()?;
                    v = v + r;
                }
                Some(b'-') => {
                    self.i += 1;
                    let r = self.term()?;
                    v = v - r;
                }
                _ => break,
            }
        }
        Some(v)
    }

    fn term(&mut self) -> Option<i128> {
        let mut v = self.unary()?;
        loop {
            self.ws();
            match self.peek() {
                Some(b'*') => {
                    self.i += 1;
                    let r = self.unary()?;
                    v = v * r;
                }
                Some(b'/') => {
                    self.i += 1;
                    let r = self.unary()?;
                    if r == 0 {
                        self.dz = true;
                        v = 0;
                    } else {
                        v = v / r;
                    }
                }
                Some(b'%') => {
                    self.i += 1;
                    let r = self.unary()?;
                    if r == 0 {
                        self.dz = true;
                        v = 0;
                    } else {
                        v = v % r;
                    }
                }
                _ => break,
            }
        }
        Some(v)
    }

    fn unary(&mut self) -> Option<i128> {
        self.ws();
        if self.peek() == Some(b'-') {
            self.i += 1;
            let v = self.unary()?;
            Some(-v)
        } else {
            self.primary()
        }
    }

    fn primary(&mut self) -> Option<i128> {
        self.ws();
        match self.peek() {
            Some(c) if c.is_ascii_digit() => {
                let mut v: i128 = 0;
                while let Some(c) = self.peek() {
                    if c.is_ascii_digit() {
                        v = v * 10 + (c - b'0') as i128;
                        self.i += 1;
                    } else {
                        break;
                    }
                }
                Some(v)
            }
            Some(b'(') => {
                self.i += 1;
                let v = self.expr()?;
                self.ws();
                if self.peek() == Some(b')') {
                    self.i += 1;
                    Some(v)
                } else {
                    None
                }
            }
            _ => None,
        }
    }
}

fn eval_line(line: &[u8]) -> String {
    let mut p = P { s: line, i: 0, dz: false };
    match p.expr() {
        None => "ERROR syntax".to_string(),
        Some(v) => {
            p.ws();
            if p.i != p.s.len() {
                return "ERROR syntax".to_string();
            }
            if p.dz {
                "ERROR division by zero".to_string()
            } else {
                v.to_string()
            }
        }
    }
}

fn run() {
    let mut data = Vec::new();
    std::io::stdin().read_to_end(&mut data).unwrap();
    let mut out = String::new();
    for piece in data.split_inclusive(|&b| b == b'\n') {
        let line = if piece.last() == Some(&b'\n') {
            &piece[..piece.len() - 1]
        } else {
            piece
        };
        out.push_str(&eval_line(line));
        out.push('\n');
    }
    let stdout = std::io::stdout();
    let mut lock = stdout.lock();
    lock.write_all(out.as_bytes()).unwrap();
    lock.flush().unwrap();
}

fn main() {
    let child = std::thread::Builder::new()
        .stack_size(512 << 20)
        .spawn(run)
        .unwrap();
    child.join().unwrap();
}
```