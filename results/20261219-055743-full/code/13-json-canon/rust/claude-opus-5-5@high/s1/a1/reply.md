The program is a recursive-descent parser over the input bytes. Validation and the surrogate and duplicate checks all happen in one left-to-right pass.

- **Syntax errors.** The parser stops at the first byte that cannot continue the text. If the input ends while the text is still incomplete, it reports the input length. This matches the "longest valid prefix" rule because every decision needs only the current byte.
- **Surrogates.** When a high-surrogate escape is parsed, the parser looks ahead for a `\u` escape with a low-surrogate value and consumes it as a pair.
  - A high surrogate with no such follower is unpaired, and so is a low surrogate that was not consumed by a pair.
  - The first unpaired one found is the earliest in the input, so its backslash offset is the one recorded.
  - It is decoded as U+FFFD so parsing can continue. This is harmless, because a surrogate error is printed instead of any output.
- **Duplicate keys.** Each object keeps a set of its decoded keys. Keys are met in input order, so the first repeat found anywhere is the one whose second occurrence starts earliest.
- **Error priority.** The surrogate and duplicate findings are only reported after the whole input has parsed without a syntax error. A surrogate finding is reported before a duplicate one.
- **Output.**
  - Object members are sorted by the byte order of their UTF-8 keys, which is code point order.
  - Numbers are copied exactly as they appear in the input.
  - Strings are re-escaped with only the escapes the spec lists.
- **Stack depth.** Parsing and printing run on a thread with a 256 MB stack, so recursion is safe at 500 levels of nesting.

```rust
use std::collections::HashSet;
use std::io::{Read, Write};

enum Val {
    Obj(Vec<(String, Val)>),
    Arr(Vec<Val>),
    Str(String),
    Raw(usize, usize),
}

struct P<'a> {
    s: &'a [u8],
    pos: usize,
    sur: Option<usize>,
    dup: Option<String>,
}

fn hexv(b: u8) -> Option<u32> {
    match b {
        b'0'..=b'9' => Some((b - b'0') as u32),
        b'a'..=b'f' => Some((b - b'a' + 10) as u32),
        b'A'..=b'F' => Some((b - b'A' + 10) as u32),
        _ => None,
    }
}

impl<'a> P<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.pos).copied()
    }
    fn ws(&mut self) {
        while let Some(b) = self.peek() {
            if b == b' ' || b == b'\t' || b == b'\n' {
                self.pos += 1;
            } else {
                break;
            }
        }
    }
    fn hex4_at(&self, p: usize) -> Option<u32> {
        if p + 4 > self.s.len() {
            return None;
        }
        let mut v = 0;
        for i in 0..4 {
            v = v * 16 + hexv(self.s[p + i])?;
        }
        Some(v)
    }
    fn value(&mut self) -> Result<Val, usize> {
        match self.peek() {
            None => Err(self.pos),
            Some(b'{') => self.object(),
            Some(b'[') => self.array(),
            Some(b'"') => Ok(Val::Str(self.string()?)),
            Some(b'-') | Some(b'0'..=b'9') => self.number(),
            Some(b't') => self.kw(b"true"),
            Some(b'f') => self.kw(b"false"),
            Some(b'n') => self.kw(b"null"),
            _ => Err(self.pos),
        }
    }
    fn kw(&mut self, lit: &[u8]) -> Result<Val, usize> {
        let st = self.pos;
        for &c in lit {
            if self.peek() != Some(c) {
                return Err(self.pos);
            }
            self.pos += 1;
        }
        Ok(Val::Raw(st, self.pos))
    }
    fn digits(&mut self) {
        while let Some(b'0'..=b'9') = self.peek() {
            self.pos += 1;
        }
    }
    fn number(&mut self) -> Result<Val, usize> {
        let st = self.pos;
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
        if let Some(b'e') | Some(b'E') = self.peek() {
            self.pos += 1;
            if let Some(b'+') | Some(b'-') = self.peek() {
                self.pos += 1;
            }
            match self.peek() {
                Some(b'0'..=b'9') => self.digits(),
                _ => return Err(self.pos),
            }
        }
        Ok(Val::Raw(st, self.pos))
    }
    fn string(&mut self) -> Result<String, usize> {
        self.pos += 1;
        let mut out: Vec<u8> = Vec::new();
        loop {
            let b = match self.peek() {
                None => return Err(self.pos),
                Some(b) => b,
            };
            if b == b'"' {
                self.pos += 1;
                break;
            }
            if b < 0x20 {
                return Err(self.pos);
            }
            if b == b'\\' {
                let bs = self.pos;
                self.pos += 1;
                let e = match self.peek() {
                    None => return Err(self.pos),
                    Some(e) => e,
                };
                let simple = match e {
                    b'"' => Some(b'"'),
                    b'\\' => Some(b'\\'),
                    b'/' => Some(b'/'),
                    b'b' => Some(8),
                    b'f' => Some(12),
                    b'n' => Some(10),
                    b'r' => Some(13),
                    b't' => Some(9),
                    b'u' => None,
                    _ => return Err(self.pos),
                };
                self.pos += 1;
                if let Some(c) = simple {
                    out.push(c);
                    continue;
                }
                let mut v: u32 = 0;
                for _ in 0..4 {
                    match self.peek().and_then(hexv) {
                        None => return Err(self.pos),
                        Some(h) => {
                            v = v * 16 + h;
                            self.pos += 1;
                        }
                    }
                }
                let ch: char;
                if (0xD800..=0xDBFF).contains(&v) {
                    let p = self.pos;
                    let mut paired = None;
                    if p + 2 <= self.s.len() && self.s[p] == b'\\' && self.s[p + 1] == b'u' {
                        if let Some(lo) = self.hex4_at(p + 2) {
                            if (0xDC00..=0xDFFF).contains(&lo) {
                                paired = Some(lo);
                            }
                        }
                    }
                    if let Some(lo) = paired {
                        self.pos += 6;
                        let cp = 0x10000 + (v - 0xD800) * 0x400 + (lo - 0xDC00);
                        ch = char::from_u32(cp).unwrap();
                    } else {
                        if self.sur.is_none() {
                            self.sur = Some(bs);
                        }
                        ch = '\u{FFFD}';
                    }
                } else if (0xDC00..=0xDFFF).contains(&v) {
                    if self.sur.is_none() {
                        self.sur = Some(bs);
                    }
                    ch = '\u{FFFD}';
                } else {
                    ch = char::from_u32(v).unwrap();
                }
                let mut buf = [0u8; 4];
                out.extend_from_slice(ch.encode_utf8(&mut buf).as_bytes());
                continue;
            }
            out.push(b);
            self.pos += 1;
        }
        Ok(String::from_utf8(out).unwrap_or_default())
    }
    fn object(&mut self) -> Result<Val, usize> {
        self.pos += 1;
        self.ws();
        let mut mem = Vec::new();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Ok(Val::Obj(mem));
        }
        let mut set: HashSet<String> = HashSet::new();
        loop {
            if self.peek() != Some(b'"') {
                return Err(self.pos);
            }
            let k = self.string()?;
            if !set.insert(k.clone()) && self.dup.is_none() {
                self.dup = Some(k.clone());
            }
            self.ws();
            if self.peek() != Some(b':') {
                return Err(self.pos);
            }
            self.pos += 1;
            self.ws();
            let v = self.value()?;
            mem.push((k, v));
            self.ws();
            match self.peek() {
                Some(b',') => {
                    self.pos += 1;
                    self.ws();
                }
                Some(b'}') => {
                    self.pos += 1;
                    break;
                }
                _ => return Err(self.pos),
            }
        }
        Ok(Val::Obj(mem))
    }
    fn array(&mut self) -> Result<Val, usize> {
        self.pos += 1;
        self.ws();
        let mut el = Vec::new();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Ok(Val::Arr(el));
        }
        loop {
            el.push(self.value()?);
            self.ws();
            match self.peek() {
                Some(b',') => {
                    self.pos += 1;
                    self.ws();
                }
                Some(b']') => {
                    self.pos += 1;
                    break;
                }
                _ => return Err(self.pos),
            }
        }
        Ok(Val::Arr(el))
    }
}

fn wstr(s: &str, o: &mut Vec<u8>) {
    o.push(b'"');
    for c in s.chars() {
        match c {
            '"' => o.extend_from_slice(b"\\\""),
            '\\' => o.extend_from_slice(b"\\\\"),
            '\u{8}' => o.extend_from_slice(b"\\b"),
            '\u{c}' => o.extend_from_slice(b"\\f"),
            '\n' => o.extend_from_slice(b"\\n"),
            '\r' => o.extend_from_slice(b"\\r"),
            '\t' => o.extend_from_slice(b"\\t"),
            c if (c as u32) < 0x20 => {
                o.extend_from_slice(format!("\\u{:04x}", c as u32).as_bytes());
            }
            c => {
                let mut buf = [0u8; 4];
                o.extend_from_slice(c.encode_utf8(&mut buf).as_bytes());
            }
        }
    }
    o.push(b'"');
}

fn emit(v: &mut Val, s: &[u8], o: &mut Vec<u8>) {
    match v {
        Val::Raw(a, b) => o.extend_from_slice(&s[*a..*b]),
        Val::Str(x) => wstr(x, o),
        Val::Arr(el) => {
            o.push(b'[');
            for (i, e) in el.iter_mut().enumerate() {
                if i > 0 {
                    o.push(b',');
                }
                emit(e, s, o);
            }
            o.push(b']');
        }
        Val::Obj(m) => {
            m.sort_by(|a, b| a.0.as_bytes().cmp(b.0.as_bytes()));
            o.push(b'{');
            for (i, (k, e)) in m.iter_mut().enumerate() {
                if i > 0 {
                    o.push(b',');
                }
                wstr(k, o);
                o.push(b':');
                emit(e, s, o);
            }
            o.push(b'}');
        }
    }
}

fn run() {
    let mut s = Vec::new();
    std::io::stdin().read_to_end(&mut s).unwrap();
    let mut p = P { s: &s, pos: 0, sur: None, dup: None };
    let res = (|| {
        p.ws();
        let v = p.value()?;
        p.ws();
        if p.pos != p.s.len() {
            return Err(p.pos);
        }
        Ok(v)
    })();
    let mut out = Vec::new();
    match res {
        Err(off) => out.extend_from_slice(format!("ERROR {}", off).as_bytes()),
        Ok(mut v) => {
            if let Some(o) = p.sur {
                out.extend_from_slice(format!("SURROGATE {}", o).as_bytes());
            } else if let Some(k) = p.dup.take() {
                out.extend_from_slice(b"DUPLICATE ");
                wstr(&k, &mut out);
            } else {
                emit(&mut v, &s, &mut out);
            }
        }
    }
    out.push(b'\n');
    std::io::stdout().write_all(&out).unwrap();
}

fn main() {
    let t = std::thread::Builder::new()
        .stack_size(256 << 20)
        .spawn(run)
        .unwrap();
    t.join().unwrap();
}
```