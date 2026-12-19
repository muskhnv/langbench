This is a single-pass recursive-descent parser that reports the first byte that cannot continue a valid JSON text. It records the earliest unpaired surrogate and the earliest duplicate key during the parse, then applies the checks in the required order: syntax, surrogates, duplicates, canonical output. I have not compiled or run it.

```rust
use std::collections::HashSet;
use std::io::{self, Read, Write};

enum Val {
    Obj(Vec<(String, Val)>),
    Arr(Vec<Val>),
    Str(String),
    Num(String),
    Bool(bool),
    Null,
}

struct P<'a> {
    s: &'a [u8],
    i: usize,
    surr: Option<usize>,
    dup: Option<(usize, String)>,
}

fn hexval(b: u8) -> Option<u32> {
    match b {
        b'0'..=b'9' => Some((b - b'0') as u32),
        b'a'..=b'f' => Some((b - b'a' + 10) as u32),
        b'A'..=b'F' => Some((b - b'A' + 10) as u32),
        _ => None,
    }
}

impl<'a> P<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.i).copied()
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

    fn is_digit(&self) -> bool {
        matches!(self.peek(), Some(b'0'..=b'9'))
    }

    fn digits(&mut self) {
        while self.is_digit() {
            self.i += 1;
        }
    }

    fn hex4(&self, p: usize) -> Result<u32, usize> {
        let mut v: u32 = 0;
        for k in 0..4 {
            let q = p + k;
            match self.s.get(q).and_then(|&b| hexval(b)) {
                Some(h) => v = v * 16 + h,
                None => return Err(q),
            }
        }
        Ok(v)
    }

    fn peek_low(&self, p: usize) -> Option<u32> {
        if self.s.get(p) == Some(&b'\\') && self.s.get(p + 1) == Some(&b'u') {
            if let Ok(v) = self.hex4(p + 2) {
                if (0xDC00..=0xDFFF).contains(&v) {
                    return Some(v);
                }
            }
        }
        None
    }

    fn mark(&mut self, bs: usize) {
        self.surr = Some(match self.surr {
            Some(x) => x.min(bs),
            None => bs,
        });
    }

    fn string(&mut self) -> Result<String, usize> {
        self.i += 1; // opening quote
        let mut buf: Vec<u8> = Vec::new();
        loop {
            let c = match self.peek() {
                None => return Err(self.i),
                Some(c) => c,
            };
            if c == b'"' {
                self.i += 1;
                break;
            }
            if c == b'\\' {
                let bs = self.i;
                self.i += 1;
                let e = match self.peek() {
                    None => return Err(self.i),
                    Some(e) => e,
                };
                match e {
                    b'"' => { buf.push(b'"'); self.i += 1; }
                    b'\\' => { buf.push(b'\\'); self.i += 1; }
                    b'/' => { buf.push(b'/'); self.i += 1; }
                    b'b' => { buf.push(8); self.i += 1; }
                    b'f' => { buf.push(12); self.i += 1; }
                    b'n' => { buf.push(10); self.i += 1; }
                    b'r' => { buf.push(13); self.i += 1; }
                    b't' => { buf.push(9); self.i += 1; }
                    b'u' => {
                        self.i += 1;
                        let v = self.hex4(self.i)?;
                        self.i += 4;
                        let ch: u32;
                        if (0xD800..=0xDBFF).contains(&v) {
                            if let Some(lo) = self.peek_low(self.i) {
                                self.i += 6;
                                ch = 0x10000 + (v - 0xD800) * 0x400 + (lo - 0xDC00);
                            } else {
                                self.mark(bs);
                                ch = 0xFFFD;
                            }
                        } else if (0xDC00..=0xDFFF).contains(&v) {
                            self.mark(bs);
                            ch = 0xFFFD;
                        } else {
                            ch = v;
                        }
                        let chr = char::from_u32(ch).unwrap_or('\u{FFFD}');
                        let mut tmp = [0u8; 4];
                        buf.extend_from_slice(chr.encode_utf8(&mut tmp).as_bytes());
                    }
                    _ => return Err(self.i),
                }
            } else if c < 0x20 {
                return Err(self.i);
            } else {
                buf.push(c);
                self.i += 1;
            }
        }
        Ok(String::from_utf8_lossy(&buf).into_owned())
    }

    fn number(&mut self) -> Result<Val, usize> {
        let start = self.i;
        if self.peek() == Some(b'-') {
            self.i += 1;
        }
        match self.peek() {
            Some(b'0') => self.i += 1,
            Some(b'1'..=b'9') => {
                self.i += 1;
                self.digits();
            }
            _ => return Err(self.i),
        }
        if self.peek() == Some(b'.') {
            self.i += 1;
            if !self.is_digit() {
                return Err(self.i);
            }
            self.digits();
        }
        if matches!(self.peek(), Some(b'e') | Some(b'E')) {
            self.i += 1;
            if matches!(self.peek(), Some(b'+') | Some(b'-')) {
                self.i += 1;
            }
            if !self.is_digit() {
                return Err(self.i);
            }
            self.digits();
        }
        Ok(Val::Num(String::from_utf8_lossy(&self.s[start..self.i]).into_owned()))
    }

    fn lit(&mut self, w: &[u8], v: Val) -> Result<Val, usize> {
        for &b in w {
            if self.peek() != Some(b) {
                return Err(self.i);
            }
            self.i += 1;
        }
        Ok(v)
    }

    fn value(&mut self) -> Result<Val, usize> {
        match self.peek() {
            None => Err(self.i),
            Some(b'{') => self.object(),
            Some(b'[') => self.array(),
            Some(b'"') => Ok(Val::Str(self.string()?)),
            Some(b'-') | Some(b'0'..=b'9') => self.number(),
            Some(b't') => self.lit(b"true", Val::Bool(true)),
            Some(b'f') => self.lit(b"false", Val::Bool(false)),
            Some(b'n') => self.lit(b"null", Val::Null),
            _ => Err(self.i),
        }
    }

    fn object(&mut self) -> Result<Val, usize> {
        self.i += 1;
        self.ws();
        let mut members: Vec<(String, Val)> = Vec::new();
        let mut seen: HashSet<String> = HashSet::new();
        if self.peek() == Some(b'}') {
            self.i += 1;
            return Ok(Val::Obj(members));
        }
        loop {
            if self.peek() != Some(b'"') {
                return Err(self.i);
            }
            let ks = self.i;
            let key = self.string()?;
            if !seen.insert(key.clone()) {
                let replace = match &self.dup {
                    Some((o, _)) => ks < *o,
                    None => true,
                };
                if replace {
                    self.dup = Some((ks, key.clone()));
                }
            }
            self.ws();
            if self.peek() != Some(b':') {
                return Err(self.i);
            }
            self.i += 1;
            self.ws();
            let v = self.value()?;
            self.ws();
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
                _ => return Err(self.i),
            }
        }
        Ok(Val::Obj(members))
    }

    fn array(&mut self) -> Result<Val, usize> {
        self.i += 1;
        self.ws();
        let mut items: Vec<Val> = Vec::new();
        if self.peek() == Some(b']') {
            self.i += 1;
            return Ok(Val::Arr(items));
        }
        loop {
            let v = self.value()?;
            items.push(v);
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
                _ => return Err(self.i),
            }
        }
        Ok(Val::Arr(items))
    }

    fn text(&mut self) -> Result<Val, usize> {
        self.ws();
        let v = self.value()?;
        self.ws();
        if self.i != self.s.len() {
            return Err(self.i);
        }
        Ok(v)
    }
}

fn write_str(s: &str, out: &mut Vec<u8>) {
    out.push(b'"');
    for c in s.chars() {
        match c {
            '"' => out.extend_from_slice(b"\\\""),
            '\\' => out.extend_from_slice(b"\\\\"),
            '\u{8}' => out.extend_from_slice(b"\\b"),
            '\u{c}' => out.extend_from_slice(b"\\f"),
            '\n' => out.extend_from_slice(b"\\n"),
            '\r' => out.extend_from_slice(b"\\r"),
            '\t' => out.extend_from_slice(b"\\t"),
            c if (c as u32) < 0x20 => {
                out.extend_from_slice(format!("\\u{:04x}", c as u32).as_bytes());
            }
            c => {
                let mut t = [0u8; 4];
                out.extend_from_slice(c.encode_utf8(&mut t).as_bytes());
            }
        }
    }
    out.push(b'"');
}

fn write_val(v: &Val, out: &mut Vec<u8>) {
    match v {
        Val::Obj(members) => {
            let mut m: Vec<&(String, Val)> = members.iter().collect();
            m.sort_by(|a, b| a.0.cmp(&b.0));
            out.push(b'{');
            for (idx, item) in m.iter().enumerate() {
                if idx > 0 {
                    out.push(b',');
                }
                write_str(&item.0, out);
                out.push(b':');
                write_val(&item.1, out);
            }
            out.push(b'}');
        }
        Val::Arr(items) => {
            out.push(b'[');
            for (idx, item) in items.iter().enumerate() {
                if idx > 0 {
                    out.push(b',');
                }
                write_val(item, out);
            }
            out.push(b']');
        }
        Val::Str(s) => write_str(s, out),
        Val::Num(s) => out.extend_from_slice(s.as_bytes()),
        Val::Bool(true) => out.extend_from_slice(b"true"),
        Val::Bool(false) => out.extend_from_slice(b"false"),
        Val::Null => out.extend_from_slice(b"null"),
    }
}

fn main() {
    let mut buf: Vec<u8> = Vec::new();
    io::stdin().read_to_end(&mut buf).unwrap();
    let mut p = P {
        s: &buf[..],
        i: 0,
        surr: None,
        dup: None,
    };
    let res = p.text();
    let mut out: Vec<u8> = Vec::new();
    match res {
        Err(off) => {
            out.extend_from_slice(format!("ERROR {}", off).as_bytes());
        }
        Ok(v) => {
            if let Some(off) = p.surr {
                out.extend_from_slice(format!("SURROGATE {}", off).as_bytes());
            } else if let Some((_, k)) = &p.dup {
                out.extend_from_slice(b"DUPLICATE ");
                write_str(k, &mut out);
            } else {
                write_val(&v, &mut out);
            }
        }
    }
    out.push(b'\n');
    io::stdout().write_all(&out).unwrap();
}
```