```rust
use std::collections::HashSet;
use std::io::{self, Read, Write};

enum Value {
    Obj(Vec<(Vec<u32>, Value)>),
    Arr(Vec<Value>),
    Str(Vec<u32>),
    Num(String),
    Lit(&'static str),
}

type R<T> = Result<T, usize>;

struct Parser<'a> {
    b: &'a [u8],
    s: &'a str,
    i: usize,
    first_sur: Option<usize>,
    first_dup: Option<(usize, Vec<u32>)>,
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        self.b.get(self.i).copied()
    }

    fn ws(&mut self) {
        while let Some(c) = self.peek() {
            if c == b' ' || c == b'\t' || c == b'\n' {
                self.i += 1;
            } else {
                break;
            }
        }
    }

    fn fail<T>(&self) -> R<T> {
        Err(self.i)
    }

    fn digit(&self) -> bool {
        matches!(self.peek(), Some(b'0'..=b'9'))
    }

    fn note_sur(&mut self, p: usize) {
        self.first_sur = Some(match self.first_sur {
            None => p,
            Some(q) => q.min(p),
        });
    }

    fn value(&mut self) -> R<Value> {
        match self.peek() {
            Some(b'{') => self.object(),
            Some(b'[') => self.array(),
            Some(b'"') => Ok(Value::Str(self.string()?)),
            Some(b'-') | Some(b'0'..=b'9') => self.number(),
            Some(b't') => {
                self.lit("true")?;
                Ok(Value::Lit("true"))
            }
            Some(b'f') => {
                self.lit("false")?;
                Ok(Value::Lit("false"))
            }
            Some(b'n') => {
                self.lit("null")?;
                Ok(Value::Lit("null"))
            }
            _ => self.fail(),
        }
    }

    fn lit(&mut self, w: &str) -> R<()> {
        for &c in w.as_bytes() {
            if self.peek() == Some(c) {
                self.i += 1;
            } else {
                return self.fail();
            }
        }
        Ok(())
    }

    fn number(&mut self) -> R<Value> {
        let start = self.i;
        if self.peek() == Some(b'-') {
            self.i += 1;
        }
        match self.peek() {
            Some(b'0') => {
                self.i += 1;
            }
            Some(b'1'..=b'9') => {
                while self.digit() {
                    self.i += 1;
                }
            }
            _ => return self.fail(),
        }
        if self.peek() == Some(b'.') {
            self.i += 1;
            if !self.digit() {
                return self.fail();
            }
            while self.digit() {
                self.i += 1;
            }
        }
        if matches!(self.peek(), Some(b'e') | Some(b'E')) {
            self.i += 1;
            if matches!(self.peek(), Some(b'+') | Some(b'-')) {
                self.i += 1;
            }
            if !self.digit() {
                return self.fail();
            }
            while self.digit() {
                self.i += 1;
            }
        }
        Ok(Value::Num(
            String::from_utf8_lossy(&self.b[start..self.i]).into_owned(),
        ))
    }

    fn hex4(&mut self) -> R<u32> {
        let mut v: u32 = 0;
        for _ in 0..4 {
            let d = match self.peek() {
                Some(c @ b'0'..=b'9') => (c - b'0') as u32,
                Some(c @ b'a'..=b'f') => (c - b'a' + 10) as u32,
                Some(c @ b'A'..=b'F') => (c - b'A' + 10) as u32,
                _ => return self.fail(),
            };
            v = v * 16 + d;
            self.i += 1;
        }
        Ok(v)
    }

    fn string(&mut self) -> R<Vec<u32>> {
        if self.peek() != Some(b'"') {
            return self.fail();
        }
        self.i += 1;
        // units: (code point or escape value, is_u_escape, backslash position)
        let mut units: Vec<(u32, bool, usize)> = Vec::new();
        loop {
            match self.peek() {
                None => return self.fail(),
                Some(b'"') => {
                    self.i += 1;
                    break;
                }
                Some(b'\\') => {
                    let bs = self.i;
                    self.i += 1;
                    let c = match self.peek() {
                        None => return self.fail(),
                        Some(c) => c,
                    };
                    let v: u32 = match c {
                        b'"' => 0x22,
                        b'\\' => 0x5C,
                        b'/' => 0x2F,
                        b'b' => 8,
                        b'f' => 12,
                        b'n' => 10,
                        b'r' => 13,
                        b't' => 9,
                        b'u' => {
                            self.i += 1;
                            let v = self.hex4()?;
                            units.push((v, true, bs));
                            continue;
                        }
                        _ => return self.fail(),
                    };
                    self.i += 1;
                    units.push((v, false, bs));
                }
                Some(c) if c < 0x20 => return self.fail(),
                Some(c) if c < 0x80 => {
                    self.i += 1;
                    units.push((c as u32, false, 0));
                }
                Some(_) => {
                    let ch = self.s[self.i..].chars().next().unwrap();
                    self.i += ch.len_utf8();
                    units.push((ch as u32, false, 0));
                }
            }
        }
        let mut out: Vec<u32> = Vec::with_capacity(units.len());
        let mut j = 0;
        while j < units.len() {
            let (v, isu, bs) = units[j];
            if isu && (0xD800..=0xDBFF).contains(&v) {
                if j + 1 < units.len()
                    && units[j + 1].1
                    && (0xDC00..=0xDFFF).contains(&units[j + 1].0)
                {
                    let l = units[j + 1].0;
                    out.push(0x10000 + (v - 0xD800) * 0x400 + (l - 0xDC00));
                    j += 2;
                    continue;
                }
                self.note_sur(bs);
            } else if isu && (0xDC00..=0xDFFF).contains(&v) {
                self.note_sur(bs);
            }
            out.push(v);
            j += 1;
        }
        Ok(out)
    }

    fn array(&mut self) -> R<Value> {
        self.i += 1;
        self.ws();
        let mut items = Vec::new();
        if self.peek() == Some(b']') {
            self.i += 1;
            return Ok(Value::Arr(items));
        }
        loop {
            items.push(self.value()?);
            self.ws();
            match self.peek() {
                Some(b',') => {
                    self.i += 1;
                    self.ws();
                }
                Some(b']') => {
                    self.i += 1;
                    break;
                }
                _ => return self.fail(),
            }
        }
        Ok(Value::Arr(items))
    }

    fn object(&mut self) -> R<Value> {
        self.i += 1;
        self.ws();
        let mut members: Vec<(Vec<u32>, Value)> = Vec::new();
        let mut seen: HashSet<Vec<u32>> = HashSet::new();
        if self.peek() == Some(b'}') {
            self.i += 1;
            return Ok(Value::Obj(members));
        }
        loop {
            let ks = self.i;
            let key = self.string()?;
            self.ws();
            if self.peek() != Some(b':') {
                return self.fail();
            }
            self.i += 1;
            self.ws();
            let v = self.value()?;
            self.ws();
            if !seen.insert(key.clone()) {
                let better = match &self.first_dup {
                    Some((p, _)) => ks < *p,
                    None => true,
                };
                if better {
                    self.first_dup = Some((ks, key.clone()));
                }
            }
            members.push((key, v));
            match self.peek() {
                Some(b',') => {
                    self.i += 1;
                    self.ws();
                }
                Some(b'}') => {
                    self.i += 1;
                    break;
                }
                _ => return self.fail(),
            }
        }
        Ok(Value::Obj(members))
    }
}

fn top(p: &mut Parser) -> R<Value> {
    p.ws();
    let v = p.value()?;
    p.ws();
    if p.i < p.b.len() {
        return Err(p.i);
    }
    Ok(v)
}

fn write_str(cps: &[u32], out: &mut String) {
    out.push('"');
    for &cp in cps {
        match cp {
            0x22 => out.push_str("\\\""),
            0x5C => out.push_str("\\\\"),
            0x08 => out.push_str("\\b"),
            0x0C => out.push_str("\\f"),
            0x0A => out.push_str("\\n"),
            0x0D => out.push_str("\\r"),
            0x09 => out.push_str("\\t"),
            c if c < 0x20 => {
                out.push_str(&format!("\\u00{:02x}", c as u8));
            }
            c => {
                out.push(char::from_u32(c).unwrap_or('\u{FFFD}'));
            }
        }
    }
    out.push('"');
}

fn emit(v: &Value, out: &mut String) {
    match v {
        Value::Obj(m) => {
            let mut refs: Vec<&(Vec<u32>, Value)> = m.iter().collect();
            refs.sort_by(|a, b| a.0.cmp(&b.0));
            out.push('{');
            for (k, e) in refs.iter().enumerate() {
                if k > 0 {
                    out.push(',');
                }
                write_str(&e.0, out);
                out.push(':');
                emit(&e.1, out);
            }
            out.push('}');
        }
        Value::Arr(items) => {
            out.push('[');
            for (k, it) in items.iter().enumerate() {
                if k > 0 {
                    out.push(',');
                }
                emit(it, out);
            }
            out.push(']');
        }
        Value::Str(cps) => write_str(cps, out),
        Value::Num(s) => out.push_str(s),
        Value::Lit(s) => out.push_str(s),
    }
}

fn main() {
    let mut bytes = Vec::new();
    io::stdin().read_to_end(&mut bytes).unwrap();
    let s_owned = match String::from_utf8(bytes.clone()) {
        Ok(s) => s,
        Err(_) => String::from_utf8_lossy(&bytes).into_owned(),
    };
    let mut p = Parser {
        b: &bytes,
        s: &s_owned,
        i: 0,
        first_sur: None,
        first_dup: None,
    };
    let stdout = io::stdout();
    let mut lock = stdout.lock();
    match top(&mut p) {
        Err(off) => {
            writeln!(lock, "ERROR {}", off).unwrap();
        }
        Ok(v) => {
            if let Some(pos) = p.first_sur {
                writeln!(lock, "SURROGATE {}", pos).unwrap();
            } else if let Some((_, key)) = &p.first_dup {
                let mut out = String::from("DUPLICATE ");
                write_str(key, &mut out);
                writeln!(lock, "{}", out).unwrap();
            } else {
                let mut out = String::new();
                emit(&v, &mut out);
                writeln!(lock, "{}", out).unwrap();
            }
        }
    }
    lock.flush().unwrap();
}
```