The program is a single-pass recursive-descent parser that validates the input, builds a value tree, and then reports the first failing check in the required order.

**Syntax errors.** The grammar can be parsed by looking only at the next byte (LL(1)), so the parser never consumes a byte that could not continue some valid JSON text. That means the first byte it rejects is exactly the end of the longest valid prefix. When the input runs out, it reports the input length. A BOM or any stray non-ASCII byte outside a string is rejected at its own offset.

**Surrogates.** While decoding a string, a high-surrogate `\u` escape is held as pending.
- If the very next item in the string is a low-surrogate `\u` escape, the two form a pair.
- Otherwise the pending high surrogate is unpaired. This covers a raw character, another escape, the end of the string, or another high surrogate.
- A low surrogate with nothing pending is also unpaired.
- The parser keeps the smallest backslash offset among unpaired escapes. In the decoded text, an unpaired surrogate is replaced by U+FFFD; this does not matter because only `SURROGATE` is printed in that case.

**Duplicates.** Each object keeps a `HashSet` of its decoded keys. Keys are parsed left to right, so the first key that fails to insert is the one whose repeat starts earliest in the input.

**Canonical output.** Decoded keys are Rust `String`s, and comparing their UTF-8 bytes gives Unicode code point order. Object members are sorted with a stable sort. Numbers are copied from the input byte range unchanged. Strings are re-escaped exactly as specified, using lowercase hex for other control characters.

The parser runs in a thread with a large stack to allow for 500 levels of nesting.

```rust
use std::collections::HashSet;
use std::io::{Read, Write};

enum V {
    Obj(Vec<(String, V)>),
    Arr(Vec<V>),
    Str(String),
    Raw(usize, usize),
}

struct P<'a> {
    s: &'a [u8],
    pos: usize,
    sur: Option<usize>,
    dup: Option<String>,
}

impl<'a> P<'a> {
    fn peek(&self) -> Option<u8> {
        if self.pos < self.s.len() { Some(self.s[self.pos]) } else { None }
    }
    fn ws(&mut self) {
        while self.pos < self.s.len() && matches!(self.s[self.pos], b' ' | b'\t' | b'\n') {
            self.pos += 1;
        }
    }
    fn mark_sur(&mut self, off: usize) {
        match self.sur {
            Some(x) if x <= off => {}
            _ => self.sur = Some(off),
        }
    }
    fn value(&mut self) -> Result<V, usize> {
        match self.peek() {
            None => Err(self.pos),
            Some(b'{') => self.obj(),
            Some(b'[') => self.arr(),
            Some(b'"') => Ok(V::Str(self.string()?)),
            Some(b'-') | Some(b'0'..=b'9') => self.number(),
            Some(b't') => self.lit(b"true"),
            Some(b'f') => self.lit(b"false"),
            Some(b'n') => self.lit(b"null"),
            _ => Err(self.pos),
        }
    }
    fn lit(&mut self, w: &[u8]) -> Result<V, usize> {
        let start = self.pos;
        for &c in w {
            if self.peek() == Some(c) {
                self.pos += 1;
            } else {
                return Err(self.pos);
            }
        }
        Ok(V::Raw(start, self.pos))
    }
    fn digits(&mut self) {
        while let Some(b'0'..=b'9') = self.peek() {
            self.pos += 1;
        }
    }
    fn number(&mut self) -> Result<V, usize> {
        let start = self.pos;
        if self.peek() == Some(b'-') {
            self.pos += 1;
        }
        match self.peek() {
            Some(b'0') => self.pos += 1,
            Some(b'1'..=b'9') => self.digits(),
            _ => return Err(self.pos),
        }
        if self.peek() == Some(b'.') {
            self.pos += 1;
            match self.peek() {
                Some(b'0'..=b'9') => self.digits(),
                _ => return Err(self.pos),
            }
        }
        if matches!(self.peek(), Some(b'e') | Some(b'E')) {
            self.pos += 1;
            if matches!(self.peek(), Some(b'+') | Some(b'-')) {
                self.pos += 1;
            }
            match self.peek() {
                Some(b'0'..=b'9') => self.digits(),
                _ => return Err(self.pos),
            }
        }
        Ok(V::Raw(start, self.pos))
    }
    fn hex4(&mut self) -> Result<u32, usize> {
        let mut v = 0u32;
        for _ in 0..4 {
            let d = match self.peek() {
                Some(c @ b'0'..=b'9') => (c - b'0') as u32,
                Some(c @ b'a'..=b'f') => (c - b'a' + 10) as u32,
                Some(c @ b'A'..=b'F') => (c - b'A' + 10) as u32,
                _ => return Err(self.pos),
            };
            v = v * 16 + d;
            self.pos += 1;
        }
        Ok(v)
    }
    fn push_cp(buf: &mut Vec<u8>, cp: u32) {
        let c = char::from_u32(cp).unwrap_or('\u{FFFD}');
        let mut tmp = [0u8; 4];
        buf.extend_from_slice(c.encode_utf8(&mut tmp).as_bytes());
    }
    fn string(&mut self) -> Result<String, usize> {
        self.pos += 1;
        let mut buf: Vec<u8> = Vec::new();
        let mut pending: Option<(u32, usize)> = None;
        loop {
            let b = match self.peek() {
                None => return Err(self.pos),
                Some(b) => b,
            };
            if b == b'"' {
                self.pos += 1;
                if let Some((_, off)) = pending.take() {
                    self.mark_sur(off);
                    Self::push_cp(&mut buf, 0xFFFD);
                }
                break;
            }
            if b == b'\\' {
                let esc = self.pos;
                self.pos += 1;
                let c = match self.peek() {
                    None => return Err(self.pos),
                    Some(c) => c,
                };
                let simple = match c {
                    b'"' => Some(b'"'),
                    b'\\' => Some(b'\\'),
                    b'/' => Some(b'/'),
                    b'b' => Some(8),
                    b'f' => Some(12),
                    b'n' => Some(b'\n'),
                    b'r' => Some(b'\r'),
                    b't' => Some(b'\t'),
                    b'u' => None,
                    _ => return Err(self.pos),
                };
                self.pos += 1;
                if let Some(ch) = simple {
                    if let Some((_, off)) = pending.take() {
                        self.mark_sur(off);
                        Self::push_cp(&mut buf, 0xFFFD);
                    }
                    buf.push(ch);
                } else {
                    let v = self.hex4()?;
                    if (0xDC00..=0xDFFF).contains(&v) {
                        if let Some((h, _)) = pending.take() {
                            let cp = 0x10000 + (h - 0xD800) * 0x400 + (v - 0xDC00);
                            Self::push_cp(&mut buf, cp);
                        } else {
                            self.mark_sur(esc);
                            Self::push_cp(&mut buf, 0xFFFD);
                        }
                    } else {
                        if let Some((_, off)) = pending.take() {
                            self.mark_sur(off);
                            Self::push_cp(&mut buf, 0xFFFD);
                        }
                        if (0xD800..=0xDBFF).contains(&v) {
                            pending = Some((v, esc));
                        } else {
                            Self::push_cp(&mut buf, v);
                        }
                    }
                }
                continue;
            }
            if b < 0x20 {
                return Err(self.pos);
            }
            if let Some((_, off)) = pending.take() {
                self.mark_sur(off);
                Self::push_cp(&mut buf, 0xFFFD);
            }
            let l = if b < 0x80 { 1 } else if b >= 0xF0 { 4 } else if b >= 0xE0 { 3 } else { 2 };
            let end = (self.pos + l).min(self.s.len());
            buf.extend_from_slice(&self.s[self.pos..end]);
            self.pos = end;
        }
        Ok(String::from_utf8(buf).unwrap_or_else(|e| String::from_utf8_lossy(e.as_bytes()).into_owned()))
    }
    fn obj(&mut self) -> Result<V, usize> {
        self.pos += 1;
        self.ws();
        let mut members = Vec::new();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Ok(V::Obj(members));
        }
        let mut seen: HashSet<String> = HashSet::new();
        loop {
            self.ws();
            if self.peek() != Some(b'"') {
                return Err(self.pos);
            }
            let key = self.string()?;
            self.ws();
            if self.peek() != Some(b':') {
                return Err(self.pos);
            }
            self.pos += 1;
            self.ws();
            if !seen.insert(key.clone()) && self.dup.is_none() {
                self.dup = Some(key.clone());
            }
            let v = self.value()?;
            self.ws();
            members.push((key, v));
            match self.peek() {
                Some(b',') => {
                    self.pos += 1;
                }
                Some(b'}') => {
                    self.pos += 1;
                    break;
                }
                _ => return Err(self.pos),
            }
        }
        Ok(V::Obj(members))
    }
    fn arr(&mut self) -> Result<V, usize> {
        self.pos += 1;
        self.ws();
        let mut items = Vec::new();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Ok(V::Arr(items));
        }
        loop {
            self.ws();
            let v = self.value()?;
            self.ws();
            items.push(v);
            match self.peek() {
                Some(b',') => {
                    self.pos += 1;
                }
                Some(b']') => {
                    self.pos += 1;
                    break;
                }
                _ => return Err(self.pos),
            }
        }
        Ok(V::Arr(items))
    }
}

fn write_str(out: &mut Vec<u8>, s: &str) {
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
                let mut tmp = [0u8; 4];
                out.extend_from_slice(c.encode_utf8(&mut tmp).as_bytes());
            }
        }
    }
    out.push(b'"');
}

fn write_v(out: &mut Vec<u8>, v: &mut V, s: &[u8]) {
    match v {
        V::Raw(a, b) => out.extend_from_slice(&s[*a..*b]),
        V::Str(x) => write_str(out, x),
        V::Arr(items) => {
            out.push(b'[');
            for (i, it) in items.iter_mut().enumerate() {
                if i > 0 {
                    out.push(b',');
                }
                write_v(out, it, s);
            }
            out.push(b']');
        }
        V::Obj(m) => {
            m.sort_by(|a, b| a.0.as_bytes().cmp(b.0.as_bytes()));
            out.push(b'{');
            for (i, (k, it)) in m.iter_mut().enumerate() {
                if i > 0 {
                    out.push(b',');
                }
                write_str(out, k);
                out.push(b':');
                write_v(out, it, s);
            }
            out.push(b'}');
        }
    }
}

fn run() {
    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    let mut p = P { s: &input, pos: 0, sur: None, dup: None };
    let res = (|| -> Result<V, usize> {
        p.ws();
        let v = p.value()?;
        p.ws();
        if p.pos != p.s.len() {
            return Err(p.pos);
        }
        Ok(v)
    })();
    let mut out: Vec<u8> = Vec::new();
    match res {
        Err(off) => out.extend_from_slice(format!("ERROR {}", off).as_bytes()),
        Ok(mut v) => {
            if let Some(off) = p.sur {
                out.extend_from_slice(format!("SURROGATE {}", off).as_bytes());
            } else if let Some(k) = p.dup.clone() {
                out.extend_from_slice(b"DUPLICATE ");
                write_str(&mut out, &k);
            } else {
                write_v(&mut out, &mut v, &input);
            }
        }
    }
    out.push(b'\n');
    let so = std::io::stdout();
    let mut lock = so.lock();
    lock.write_all(&out).unwrap();
    lock.flush().unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```