```rust
use std::io::{self, Read, Write};

struct Parser<'a> {
    s: &'a [u8],
    i: usize,
    dz: bool,
}

impl<'a> Parser<'a> {
    fn skip_ws(&mut self) {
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

    fn expr(&mut self) -> Result<i128, ()> {
        let mut v = self.term()?;
        loop {
            self.skip_ws();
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
        Ok(v)
    }

    fn term(&mut self) -> Result<i128, ()> {
        let mut v = self.unary()?;
        loop {
            self.skip_ws();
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
        Ok(v)
    }

    fn unary(&mut self) -> Result<i128, ()> {
        let mut neg = false;
        self.skip_ws();
        while let Some(b'-') = self.peek() {
            neg = !neg;
            self.i += 1;
            self.skip_ws();
        }
        let v = self.primary()?;
        Ok(if neg { -v } else { v })
    }

    fn primary(&mut self) -> Result<i128, ()> {
        self.skip_ws();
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
                Ok(v)
            }
            Some(b'(') => {
                self.i += 1;
                let v = self.expr()?;
                self.skip_ws();
                if self.peek() == Some(b')') {
                    self.i += 1;
                    Ok(v)
                } else {
                    Err(())
                }
            }
            _ => Err(()),
        }
    }
}

fn eval_line(line: &[u8]) -> String {
    let mut p = Parser { s: line, i: 0, dz: false };
    let res = p.expr();
    let res = match res {
        Ok(v) => {
            p.skip_ws();
            if p.i != line.len() {
                Err(())
            } else {
                Ok(v)
            }
        }
        Err(()) => Err(()),
    };
    match res {
        Err(()) => "ERROR syntax".to_string(),
        Ok(v) => {
            if p.dz {
                "ERROR division by zero".to_string()
            } else {
                v.to_string()
            }
        }
    }
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut pieces: Vec<&[u8]> = input.split(|&b| b == b'\n').collect();
    if let Some(last) = pieces.last() {
        if last.is_empty() {
            pieces.pop();
        }
    }

    let mut out = String::new();
    for line in pieces {
        out.push_str(&eval_line(line));
        out.push('\n');
    }

    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
    handle.flush().unwrap();
}
```