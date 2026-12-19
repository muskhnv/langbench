The program parses the whole input with a recursive-descent parser that stops at the first byte that cannot continue a valid JSON text. It builds a value tree and records the first unpaired surrogate and the first repeated key. The checks are then reported in priority order: syntax, surrogate, duplicate. If all pass, it prints the canonical form.

- **Syntax offsets.** Every check looks at exactly one byte and fails at that byte's position. If the input ends while the text is incomplete, the offset is the input length. Non-ASCII bytes are always 0x80 or above, so working byte by byte gives correct UTF-8 byte offsets.
- **Surrogates.** When a high surrogate escape is decoded, the parser looks ahead for an immediately following well-formed `\uXXXX` low surrogate and consumes the pair if found. Any other surrogate escape is recorded as unpaired at the offset of its backslash. Only the first one encountered is kept, which is the leftmost in the input. If the lookahead is malformed, normal parsing then reports the syntax error, which takes priority.
- **Duplicates.** Keys are checked against a per-object set at the moment each key is parsed. Parsing runs left to right, including into nested objects, so the first duplicate found is the one whose second occurrence starts earliest. An unpaired surrogate inside a key is decoded as U+FFFD. This cannot cause a wrong duplicate report, because any unpaired surrogate already produces a `SURROGATE` result first.
- **Ordering.** Keys are stored as Rust `String`s. Comparing them compares UTF-8 bytes, which is the same as code point order.
- **Stack.** The work runs in a thread with a 256 MB stack, so recursion to depth 500 is safe.

```rust
use std::collections::HashSet;
use std::io::{Read, Write};

enum V {
    Obj(Vec<(String, V)>),
    Arr(Vec<V>),
    Str(String),
    Raw(usize, usize),
}

struct P {
    s: Vec<u8>,
    i: usize,
    sur: Option<usize>,
    dup: Option<String>,
}

type R<T> = Result<T, usize>;

fn hexv(c: u8) -> Option<u32> {
    match c {
        b'0'..=b'9' => Some((c - b'0') as u32),
        b'a'..=b'f' => Some((c - b'a' + 10) as u32),
        b'A'..=b'F' => Some((c - b'A' + 10) as u32),
        _ => None,
    }
}

impl P {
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
    fn value(&mut self) -> R<V> {
        match self.peek() {
            None => Err(self.i),
            Some(b'{') => self.object(),
            Some(b'[') => self.array(),
            Some(b'"') => Ok(V::Str(self.string()?)),
            Some(b'-') | Some(b'0'..=b'9') => self.number(),
            Some(b't') => self.lit(b"true"),
            Some(b'f') => self.lit(b"false"),
            Some(b'n') => self.lit(b"null"),
            _ => Err(self.i),
        }
    }
    fn lit(&mut self, w: &[u8]) -> R<V> {
        let st = self.i;
        for &b in w {
            if self.peek() != Some(b) {
                return Err(self.i);
            }
            self.i += 1;
        }
        Ok(V::Raw(st, self.i))
    }
    fn digit(&self) -> bool {
        matches!(self.peek(), Some(b'0'..=b'9'))
    }
    fn number(&mut self) -> R<V> {
        let st = self.i;
        if self.peek() == Some(b'-') {
            self.i += 1;
        }
        match self.peek() {
            Some(b'0') => self.i += 1,
            Some(b'1'..=b'9') => {
                while self.digit() {
                    self.i += 1;
                }
            }
            _ => return Err(self.i),
        }
        if self.peek() == Some(b'.') {
            self.i += 1;
            if !self.digit() {
                return Err(self.i);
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
                return Err(self.i);
            }
            while self.digit() {
                self.i += 1;
            }
        }
        Ok(V::Raw(st, self.i))
    }
    fn hex4(&mut self) -> R<u32> {
        let mut v = 0u32;
        for _ in 0..4 {
            match self.peek().and_then(hexv) {
                Some(h) => {
                    v = v * 16 + h;
                    self.i += 1;
                }
                None => return Err(self.i),
            }
        }
        Ok(v)
    }
    fn look_low(&self) -> Option<u32> {
        let j = self.i;
        if j + 6 > self.s.len() {
            return None;
        }
        if self.s[j] != b'\\' || self.s[j + 1] != b'u' {
            return None;
        }
        let mut v = 0u32;
        for k in 0..4 {
            v = v * 16 + hexv(self.s[j + 2 + k])?;
        }
        if (0xDC00..=0xDFFF).contains(&v) {
            Some(v)
        } else {
            None
        }
    }
    fn push_char(buf: &mut Vec<u8>, cp: u32) {
        let c = char::from_u32(cp).unwrap_or('\u{FFFD}');
        let mut b = [0u8; 4];
        buf.extend_from_slice(c.encode_utf8(&mut b).as_bytes());
    }
    fn string(&mut self) -> R<String> {
        self.i += 1;
        let mut buf: Vec<u8> = Vec::new();
        loop {
            match self.peek() {
                None => return Err(self.i),
                Some(b'"') => {
                    self.i += 1;
                    break;
                }
                Some(b'\\') => {
                    let bs = self.i;
                    self.i += 1;
                    let c = match self.peek() {
                        None => return Err(self.i),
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
                        _ => None,
                    };
                    if let Some(x) = simple {
                        buf.push(x);
                        self.i += 1;
                    } else if c == b'u' {
                        self.i += 1;
                        let v = self.hex4()?;
                        if (0xD800..=0xDBFF).contains(&v) {
                            if let Some(lo) = self.look_low() {
                                self.i += 6;
                                let cp = 0x10000 + (v - 0xD800) * 0x400 + (lo - 0xDC00);
                                Self::push_char(&mut buf, cp);
                            } else {
                                if self.sur.is_none() {
                                    self.sur = Some(bs);
                                }
                                Self::push_char(&mut buf, 0xFFFD);
                            }
                        } else if (0xDC00..=0xDFFF).contains(&v) {
                            if self.sur.is_none() {
                                self.sur = Some(bs);
                            }
                            Self::push_char(&mut buf, 0xFFFD);
                        } else {
                            Self::push_char(&mut buf, v);
                        }
                    } else {
                        return Err(self.i);
                    }
                }
                Some(c) if c < 0x20 => return Err(self.i),
                Some(c) => {
                    buf.push(c);
                    self.i += 1;
                }
            }
        }
        Ok(String::from_utf8(buf).unwrap_or_default())
    }
    fn object(&mut self) -> R<V> {
        self.i += 1;
        self.ws();
        let mut mem = Vec::new();
        if self.peek() == Some(b'}') {
            self.i += 1;
            return Ok(V::Obj(mem));
        }
        let mut seen: HashSet<String> = HashSet::new();
        loop {
            if self.peek() != Some(b'"') {
                return Err(self.i);
            }
            let k = self.string()?;
            if self.dup.is_none() && seen.contains(&k) {
                self.dup = Some(k.clone());
            }
            seen.insert(k.clone());
            self.ws();
            if self.peek() != Some(b':') {
                return Err(self.i);
            }
            self.i += 1;
            self.ws();
            let v = self.value()?;
            mem.push((k, v));
            self.ws();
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
        Ok(V::Obj(mem))
    }
    fn array(&mut self) -> R<V> {
        self.i += 1;
        self.ws();
        let mut el = Vec::new();
        if self.peek() == Some(b']') {
            self.i += 1;
            return Ok(V::Arr(el));
        }
        loop {
            let v = self.value()?;
            el.push(v);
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
        Ok(V::Arr(el))
    }
}

fn wstr(out: &mut Vec<u8>, s: &str) {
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
                let mut b = [0u8; 4];
                out.extend_from_slice(c.encode_utf8(&mut b).as_bytes());
            }
        }
    }
    out.push(b'"');
}

fn emit(out: &mut Vec<u8>, v: &mut V, src: &[u8]) {
    match v {
        V::Raw(a, b) => out.extend_from_slice(&src[*a..*b]),
        V::Str(s) => wstr(out, s),
        V::Arr(el) => {
            out.push(b'[');
            for (k, e) in el.iter_mut().enumerate() {
                if k > 0 {
                    out.push(b',');
                }
                emit(out, e, src);
            }
            out.push(b']');
        }
        V::Obj(mem) => {
            mem.sort_by(|a, b| a.0.cmp(&b.0));
            out.push(b'{');
            for (k, (key, e)) in mem.iter_mut().enumerate() {
                if k > 0 {
                    out.push(b',');
                }
                wstr(out, key);
                out.push(b':');
                emit(out, e, src);
            }
            out.push(b'}');
        }
    }
}

fn run() {
    let mut s = Vec::new();
    std::io::stdin().read_to_end(&mut s).unwrap();
    let mut p = P { s, i: 0, sur: None, dup: None };
    let res: R<V> = (|| {
        p.ws();
        let v = p.value()?;
        p.ws();
        if p.i != p.s.len() {
            return Err(p.i);
        }
        Ok(v)
    })();
    let mut out: Vec<u8> = Vec::new();
    match res {
        Err(off) => out.extend_from_slice(format!("ERROR {}", off).as_bytes()),
        Ok(mut v) => {
            if let Some(o) = p.sur {
                out.extend_from_slice(format!("SURROGATE {}", o).as_bytes());
            } else if let Some(k) = &p.dup {
                out.extend_from_slice(b"DUPLICATE ");
                wstr(&mut out, k);
            } else {
                emit(&mut out, &mut v, &p.s);
            }
        }
    }
    out.push(b'\n');
    let so = std::io::stdout();
    let mut l = so.lock();
    l.write_all(&out).unwrap();
    l.flush().unwrap();
}

fn main() {
    let t = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    t.join().unwrap();
}
```