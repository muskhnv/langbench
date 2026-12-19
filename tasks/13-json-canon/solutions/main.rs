use std::io::{self, Read, Write};

// One pass of recursive descent validates the input, decodes strings and
// builds a tree. Every object's members are sorted by decoded key when the
// object closes, which also brings duplicate keys next to each other.

enum Value<'a> {
    Str(Vec<u8>),
    Raw(&'a [u8]), // number or literal, copied from the input
    Array(Vec<Value<'a>>),
    Object(Vec<Member<'a>>),
}

struct Member<'a> {
    key: Vec<u8>,
    key_pos: usize,
    value: Value<'a>,
}

/// Byte offset of the first byte that cannot continue any valid JSON text.
type SyntaxError = usize;

struct Parser<'a> {
    s: &'a [u8],
    pos: usize,
    first_surrogate: Option<usize>, // backslash of the first unpaired surrogate escape
    dup: Option<(usize, Vec<u8>)>,  // earliest repeated key: (input offset, key)
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Result<u8, SyntaxError> {
        self.s.get(self.pos).copied().ok_or(self.s.len())
    }

    fn at(&self, i: usize) -> Option<u8> {
        self.s.get(i).copied()
    }

    fn skip_ws(&mut self) {
        while matches!(self.at(self.pos), Some(b' ' | b'\t' | b'\n')) {
            self.pos += 1;
        }
    }

    fn expect(&mut self, c: u8) -> Result<(), SyntaxError> {
        if self.peek()? != c {
            return Err(self.pos);
        }
        self.pos += 1;
        Ok(())
    }

    /// Reads up to four hex digits at s[i..]; returns the value and how many there were.
    fn hex4(&self, i: usize) -> (u32, usize) {
        let mut v = 0;
        for k in 0..4 {
            match self.at(i + k).and_then(|c| (c as char).to_digit(16)) {
                Some(d) => v = v * 16 + d,
                None => return (v, k),
            }
        }
        (v, 4)
    }

    fn skip_digits(&mut self) {
        while matches!(self.at(self.pos), Some(b'0'..=b'9')) {
            self.pos += 1;
        }
    }

    /// s[pos] == '"'. Returns the decoded string.
    fn string(&mut self) -> Result<Vec<u8>, SyntaxError> {
        self.pos += 1;
        let mut out = Vec::new();
        loop {
            let c = self.peek()?;
            match c {
                b'"' => break,
                0..0x20 => return Err(self.pos),
                b'\\' => {}
                _ => {
                    out.push(c);
                    self.pos += 1;
                    continue;
                }
            }
            let backslash = self.pos;
            self.pos += 1;
            let e = self.peek()?;
            self.pos += 1;
            let short = match e {
                b'"' | b'\\' | b'/' => e,
                b'b' => 0x08,
                b'f' => 0x0C,
                b'n' => b'\n',
                b'r' => b'\r',
                b't' => b'\t',
                b'u' => {
                    let (v, k) = self.hex4(self.pos);
                    if k < 4 {
                        return Err(self.pos + k);
                    }
                    self.pos += 4;
                    push_utf8(&mut out, self.escape(v, backslash));
                    continue;
                }
                _ => return Err(self.pos - 1),
            };
            out.push(short);
        }
        self.pos += 1;
        Ok(out)
    }

    /// Resolves the code unit `v` of a `\u` escape that ends at `pos`,
    /// consuming a following low-surrogate escape when they form a pair.
    fn escape(&mut self, v: u32, backslash: usize) -> u32 {
        if (0xD800..0xDC00).contains(&v) && self.at(self.pos) == Some(b'\\') && self.at(self.pos + 1) == Some(b'u') {
            let (low, k) = self.hex4(self.pos + 2);
            if k == 4 && (0xDC00..0xE000).contains(&low) {
                self.pos += 6;
                return 0x10000 + ((v - 0xD800) << 10) + (low - 0xDC00);
            }
        }
        if (0xD800..0xE000).contains(&v) {
            self.first_surrogate.get_or_insert(backslash);
        }
        v
    }

    fn number(&mut self) -> Result<(), SyntaxError> {
        if self.peek()? == b'-' {
            self.pos += 1;
        }
        match self.peek()? {
            b'0' => self.pos += 1,
            b'1'..=b'9' => self.skip_digits(),
            _ => return Err(self.pos),
        }
        if self.at(self.pos) == Some(b'.') {
            self.pos += 1;
            if !self.peek()?.is_ascii_digit() {
                return Err(self.pos);
            }
            self.skip_digits();
        }
        if matches!(self.at(self.pos), Some(b'e' | b'E')) {
            self.pos += 1;
            if matches!(self.at(self.pos), Some(b'+' | b'-')) {
                self.pos += 1;
            }
            if !self.peek()?.is_ascii_digit() {
                return Err(self.pos);
            }
            self.skip_digits();
        }
        Ok(())
    }

    fn value(&mut self) -> Result<Value<'a>, SyntaxError> {
        let start = self.pos;
        match self.peek()? {
            b'[' => {
                self.pos += 1;
                self.skip_ws();
                let mut items = Vec::new();
                if self.peek()? != b']' {
                    loop {
                        items.push(self.value()?);
                        self.skip_ws();
                        if self.peek()? == b']' {
                            break;
                        }
                        self.expect(b',')?;
                        self.skip_ws();
                    }
                }
                self.pos += 1;
                Ok(Value::Array(items))
            }
            b'{' => {
                self.pos += 1;
                self.skip_ws();
                let mut members = Vec::new();
                if self.peek()? != b'}' {
                    loop {
                        if self.peek()? != b'"' {
                            return Err(self.pos);
                        }
                        let key_pos = self.pos;
                        let key = self.string()?;
                        self.skip_ws();
                        self.expect(b':')?;
                        self.skip_ws();
                        let value = self.value()?;
                        members.push(Member { key, key_pos, value });
                        self.skip_ws();
                        if self.peek()? == b'}' {
                            break;
                        }
                        self.expect(b',')?;
                        self.skip_ws();
                    }
                }
                self.pos += 1;
                self.close_object(&mut members);
                Ok(Value::Object(members))
            }
            b'"' => Ok(Value::Str(self.string()?)),
            b'-' | b'0'..=b'9' => {
                self.number()?;
                Ok(Value::Raw(&self.s[start..self.pos]))
            }
            c @ (b't' | b'f' | b'n') => {
                let lit: &[u8] = match c {
                    b't' => b"true",
                    b'f' => b"false",
                    _ => b"null",
                };
                for &b in lit {
                    self.expect(b)?;
                }
                Ok(Value::Raw(&self.s[start..self.pos]))
            }
            _ => Err(self.pos),
        }
    }

    fn close_object(&mut self, members: &mut [Member]) {
        // Byte order of UTF-8 is code point order; ties keep input order.
        members.sort_by(|a, b| a.key.cmp(&b.key).then(a.key_pos.cmp(&b.key_pos)));
        for w in members.windows(2) {
            if w[0].key == w[1].key && self.dup.as_ref().is_none_or(|(p, _)| w[1].key_pos < *p) {
                self.dup = Some((w[1].key_pos, w[1].key.clone()));
            }
        }
    }

    fn document(&mut self) -> Result<Value<'a>, SyntaxError> {
        self.skip_ws();
        let root = self.value()?;
        self.skip_ws();
        if self.pos < self.s.len() {
            return Err(self.pos);
        }
        Ok(root)
    }
}

fn push_utf8(out: &mut Vec<u8>, cp: u32) {
    // Lone surrogates are encoded too; such documents are rejected anyway.
    let b = |x: u32| x as u8;
    match cp {
        0..0x80 => out.push(b(cp)),
        0x80..0x800 => out.extend([b(0xC0 | cp >> 6), b(0x80 | cp & 0x3F)]),
        0x800..0x10000 => out.extend([b(0xE0 | cp >> 12), b(0x80 | cp >> 6 & 0x3F), b(0x80 | cp & 0x3F)]),
        _ => out.extend([b(0xF0 | cp >> 18), b(0x80 | cp >> 12 & 0x3F), b(0x80 | cp >> 6 & 0x3F), b(0x80 | cp & 0x3F)]),
    }
}

fn write_string(out: &mut Vec<u8>, s: &[u8]) {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    out.push(b'"');
    for &c in s {
        match c {
            b'"' => out.extend_from_slice(b"\\\""),
            b'\\' => out.extend_from_slice(b"\\\\"),
            0x08 => out.extend_from_slice(b"\\b"),
            0x0C => out.extend_from_slice(b"\\f"),
            b'\n' => out.extend_from_slice(b"\\n"),
            b'\r' => out.extend_from_slice(b"\\r"),
            b'\t' => out.extend_from_slice(b"\\t"),
            0..0x20 => out.extend_from_slice(&[b'\\', b'u', b'0', b'0', HEX[(c >> 4) as usize], HEX[(c & 15) as usize]]),
            _ => out.push(c),
        }
    }
    out.push(b'"');
}

fn emit(out: &mut Vec<u8>, v: &Value) {
    match v {
        Value::Str(s) => write_string(out, s),
        Value::Raw(r) => out.extend_from_slice(r),
        Value::Array(items) => {
            out.push(b'[');
            for (i, item) in items.iter().enumerate() {
                if i > 0 {
                    out.push(b',');
                }
                emit(out, item);
            }
            out.push(b']');
        }
        Value::Object(members) => {
            out.push(b'{');
            for (i, m) in members.iter().enumerate() {
                if i > 0 {
                    out.push(b',');
                }
                write_string(out, &m.key);
                out.push(b':');
                emit(out, &m.value);
            }
            out.push(b'}');
        }
    }
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut p = Parser { s: &input, pos: 0, first_surrogate: None, dup: None };
    let mut out = Vec::with_capacity(input.len() + 16);
    match p.document() {
        Err(off) => out.extend_from_slice(format!("ERROR {off}\n").as_bytes()),
        Ok(root) => {
            if let Some(off) = p.first_surrogate {
                out.extend_from_slice(format!("SURROGATE {off}\n").as_bytes());
            } else if let Some((_, key)) = &p.dup {
                out.extend_from_slice(b"DUPLICATE ");
                write_string(&mut out, key);
                out.push(b'\n');
            } else {
                emit(&mut out, &root);
                out.push(b'\n');
            }
        }
    }
    io::stdout().write_all(&out).unwrap();
}
