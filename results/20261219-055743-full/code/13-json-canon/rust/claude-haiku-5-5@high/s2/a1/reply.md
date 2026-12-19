```rust
use std::collections::HashSet;
use std::io::{self, Read, Write};

enum V {
    Obj(Vec<(String, V)>),
    Arr(Vec<V>),
    Str(String),
    Num(String),
    Bool(bool),
    Null,
}

struct P<'a> {
    b: &'a [u8],
    i: usize,
    surr: Option<usize>,
    dup: Option<(usize, String)>,
}

fn hex_val(c: u8) -> Option<u32> {
    match c {
        b'0'..=b'9' => Some((c - b'0') as u32),
        b'a'..=b'f' => Some((c - b'a' + 10) as u32),
        b'A'..=b'F' => Some((c - b'A' + 10) as u32),
        _ => None,
    }
}

impl<'a> P<'a> {
    fn ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\t' | b'\n') {
            self.i += 1;
        }
    }

    fn lit(&mut self, s: &[u8]) -> Result<(), usize> {
        for &c in s {
            if self.i >= self.b.len() || self.b[self.i] != c {
                return Err(self.i);
            }
            self.i += 1;
        }
        Ok(())
    }

    fn value(&mut self) -> Result<V, usize> {
        let n = self.b.len();
        if self.i >= n {
            return Err(n);
        }
        match self.b[self.i] {
            b'{' => self.object(),
            b'[' => self.array(),
            b'"' => {
                let (s, _) = self.string()?;
                Ok(V::Str(s))
            }
            b'-' | b'0'..=b'9' => self.number(),
            b't' => {
                self.lit(b"true")?;
                Ok(V::Bool(true))
            }
            b'f' => {
                self.lit(b"false")?;
                Ok(V::Bool(false))
            }
            b'n' => {
                self.lit(b"null")?;
                Ok(V::Null)
            }
            _ => Err(self.i),
        }
    }

    fn number(&mut self) -> Result<V, usize> {
        let b = self.b;
        let n = b.len();
        let start = self.i;
        if b[self.i] == b'-' {
            self.i += 1;
        }
        if self.i >= n {
            return Err(self.i);
        }
        if b[self.i] == b'0' {
            self.i += 1;
        } else if (b'1'..=b'9').contains(&b[self.i]) {
            while self.i < n && b[self.i].is_ascii_digit() {
                self.i += 1;
            }
        } else {
            return Err(self.i);
        }
        if self.i < n && b[self.i] == b'.' {
            self.i += 1;
            if self.i >= n || !b[self.i].is_ascii_digit() {
                return Err(self.i);
            }
            while self.i < n && b[self.i].is_ascii_digit() {
                self.i += 1;
            }
        }
        if self.i < n && (b[self.i] == b'e' || b[self.i] == b'E') {
            self.i += 1;
            if self.i < n && (b[self.i] == b'+' || b[self.i] == b'-') {
                self.i += 1;
            }
            if self.i >= n || !b[self.i].is_ascii_digit() {
                return Err(self.i);
            }
            while self.i < n && b[self.i].is_ascii_digit() {
                self.i += 1;
            }
        }
        Ok(V::Num(String::from_utf8_lossy(&b[start..self.i]).into_owned()))
    }

    // precondition: b[i] == 'u'; advances past 'u' and four hex digits
    fn hex4(&mut self) -> Result<u32, usize> {
        let n = self.b.len();
        self.i += 1;
        let mut v: u32 = 0;
        for _ in 0..4 {
            if self.i >= n {
                return Err(n);
            }
            match hex_val(self.b[self.i]) {
                Some(d) => v = v * 16 + d,
                None => return Err(self.i),
            }
            self.i += 1;
        }
        Ok(v)
    }

    fn record_surr(&mut self, bs: usize) {
        self.surr = Some(match self.surr {
            Some(p) => p.min(bs),
            None => bs,
        });
    }

    fn string(&mut self) -> Result<(String, usize), usize> {
        let n = self.b.len();
        let start = self.i;
        self.i += 1;
        let mut buf: Vec<u8> = Vec::new();
        loop {
            if self.i >= n {
                return Err(n);
            }
            let c = self.b[self.i];
            if c == b'"' {
                self.i += 1;
                break;
            }
            if c < 0x20 {
                return Err(self.i);
            }
            if c != b'\\' {
                buf.push(c);
                self.i += 1;
                continue;
            }
            let bs = self.i;
            self.i += 1;
            if self.i >= n {
                return Err(n);
            }
            let e = self.b[self.i];
            let simple: Option<char> = match e {
                b'"' => Some('"'),
                b'\\' => Some('\\'),
                b'/' => Some('/'),
                b'b' => Some('\u{8}'),
                b'f' => Some('\u{c}'),
                b'n' => Some('\n'),
                b'r' => Some('\r'),
                b't' => Some('\t'),
                _ => None,
            };
            if let Some(ch) = simple {
                let mut tmp = [0u8; 4];
                buf.extend_from_slice(ch.encode_utf8(&mut tmp).as_bytes());
                self.i += 1;
                continue;
            }
            if e != b'u' {
                return Err(self.i);
            }
            let v = self.hex4()?;
            if (0xD800..=0xDBFF).contains(&v) {
                // peek for a following low-surrogate escape
                let mut lo: Option<u32> = None;
                if self.i + 1 < n && self.b[self.i] == b'\\' && self.b[self.i + 1] == b'u' {
                    let mut ok = true;
                    let mut w: u32 = 0;
                    for k in 0..4 {
                        let idx = self.i + 2 + k;
                        if idx >= n {
                            ok = false;
                            break;
                        }
                        match hex_val(self.b[idx]) {
                            Some(d) => w = w * 16 + d,
                            None => {
                                ok = false;
                                break;
                            }
                        }
                    }
                    if ok && (0xDC00..=0xDFFF).contains(&w) {
                        lo = Some(w);
                    }
                }
                if let Some(w) = lo {
                    self.i += 6;
                    let cp = 0x10000 + (v - 0xD800) * 0x400 + (w - 0xDC00);
                    let ch = char::from_u32(cp).unwrap();
                    let mut tmp = [0u8; 4];
                    buf.extend_from_slice(ch.encode_utf8(&mut tmp).as_bytes());
                } else {
                    self.record_surr(bs);
                    let mut tmp = [0u8; 4];
                    buf.extend_from_slice('\u{FFFD}'.encode_utf8(&mut tmp).as_bytes());
                }
            } else if (0xDC00..=0xDFFF).contains(&v) {
                self.record_surr(bs);
                let mut tmp = [0u8; 4];
                buf.extend_from_slice('\u{FFFD}'.encode_utf8(&mut tmp).as_bytes());
            } else {
                let ch = char::from_u32(v).unwrap();
                let mut tmp = [0u8; 4];
                buf.extend_from_slice(ch.encode_utf8(&mut tmp).as_bytes());
            }
        }
        Ok((String::from_utf8_lossy(&buf).into_owned(), start))
    }

    fn object(&mut self) -> Result<V, usize> {
        let n = self.b.len();
        self.i += 1;
        self.ws();
        if self.i < n && self.b[self.i] == b'}' {
            self.i += 1;
            return Ok(V::Obj(Vec::new()));
        }
        let mut members: Vec<(String, V)> = Vec::new();
        let mut seen: HashSet<String> = HashSet::new();
        loop {
            if self.i >= n {
                return Err(n);
            }
            if self.b[self.i] != b'"' {
                return Err(self.i);
            }
            let (k, kpos) = self.string()?;
            self.ws();
            if self.i >= n {
                return Err(n);
            }
            if self.b[self.i] != b':' {
                return Err(self.i);
            }
            self.i += 1;
            self.ws();
            let v = self.value()?;
            self.ws();
            if !seen.insert(k.clone()) {
                let better = match &self.dup {
                    Some((p, _)) => kpos < *p,
                    None => true,
                };
                if better {
                    self.dup = Some((kpos, k.clone()));
                }
            }
            members.push((k, v));
            if self.i >= n {
                return Err(n);
            }
            match self.b[self.i] {
                b',' => {
                    self.i += 1;
                    self.ws();
                }
                b'}' => {
                    self.i += 1;
                    break;
                }
                _ => return Err(self.i),
            }
        }
        Ok(V::Obj(members))
    }

    fn array(&mut self) -> Result<V, usize> {
        let n = self.b.len();
        self.i += 1;
        self.ws();
        if self.i < n && self.b[self.i] == b']' {
            self.i += 1;
            return Ok(V::Arr(Vec::new()));
        }
        let mut items: Vec<V> = Vec::new();
        loop {
            let v = self.value()?;
            items.push(v);
            self.ws();
            if self.i >= n {
                return Err(n);
            }
            match self.b[self.i] {
                b',' => {
                    self.i += 1;
                    self.ws();
                }
                b']' => {
                    self.i += 1;
                    break;
                }
                _ => return Err(self.i),
            }
        }
        Ok(V::Arr(items))
    }

    fn top(&mut self) -> Result<V, usize> {
        self.ws();
        let v = self.value()?;
        self.ws();
        if self.i != self.b.len() {
            return Err(self.i);
        }
        Ok(v)
    }
}

fn write_str(out: &mut String, s: &str) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn canon(v: &V, out: &mut String) {
    match v {
        V::Obj(m) => {
            out.push('{');
            let mut idx: Vec<&(String, V)> = m.iter().collect();
            idx.sort_by(|a, b| a.0.cmp(&b.0));
            for (j, item) in idx.iter().enumerate() {
                if j > 0 {
                    out.push(',');
                }
                write_str(out, &item.0);
                out.push(':');
                canon(&item.1, out);
            }
            out.push('}');
        }
        V::Arr(a) => {
            out.push('[');
            for (j, x) in a.iter().enumerate() {
                if j > 0 {
                    out.push(',');
                }
                canon(x, out);
            }
            out.push(']');
        }
        V::Str(s) => write_str(out, s),
        V::Num(s) => out.push_str(s),
        V::Bool(true) => out.push_str("true"),
        V::Bool(false) => out.push_str("false"),
        V::Null => out.push_str("null"),
    }
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let mut p = P {
        b: &input,
        i: 0,
        surr: None,
        dup: None,
    };
    let stdout = io::stdout();
    let mut lock = stdout.lock();
    match p.top() {
        Err(off) => {
            writeln!(lock, "ERROR {}", off).unwrap();
        }
        Ok(v) => {
            if let Some(s) = p.surr {
                writeln!(lock, "SURROGATE {}", s).unwrap();
            } else if let Some((_, k)) = &p.dup {
                let mut out = String::new();
                write_str(&mut out, k);
                writeln!(lock, "DUPLICATE {}", out).unwrap();
            } else {
                let mut out = String::new();
                canon(&v, &mut out);
                writeln!(lock, "{}", out).unwrap();
            }
        }
    }
}
```