```rust
use std::io::{self, Read, Write};

const ALL: u128 = u128::MAX;
const ESC: &[u8] = b"\\.[]()|*+?{}^-";

#[derive(Clone)]
enum Node {
    Lit(u128),
    Cat(Vec<Node>),
    Alt(Vec<Node>),
    Rep(Box<Node>, u32, Option<u32>),
}

type R<T> = Result<T, ()>;

struct Parser<'a> {
    s: &'a [u8],
    pos: usize,
}

fn bit(c: u8) -> u128 {
    if c < 128 { 1u128 << c } else { 0 }
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.pos).copied()
    }

    fn parse_regex(&mut self) -> R<Node> {
        let mut alts = vec![self.parse_branch()?];
        while self.peek() == Some(b'|') {
            self.pos += 1;
            alts.push(self.parse_branch()?);
        }
        if alts.len() == 1 {
            Ok(alts.pop().unwrap())
        } else {
            Ok(Node::Alt(alts))
        }
    }

    fn parse_branch(&mut self) -> R<Node> {
        let mut items = Vec::new();
        loop {
            match self.peek() {
                None | Some(b'|') | Some(b')') => break,
                _ => items.push(self.parse_piece()?),
            }
        }
        if items.len() == 1 {
            Ok(items.pop().unwrap())
        } else {
            Ok(Node::Cat(items))
        }
    }

    fn parse_piece(&mut self) -> R<Node> {
        let mut node = self.parse_atom()?;
        loop {
            match self.peek() {
                Some(b'*') => {
                    self.pos += 1;
                    node = Node::Rep(Box::new(node), 0, None);
                }
                Some(b'+') => {
                    self.pos += 1;
                    node = Node::Rep(Box::new(node), 1, None);
                }
                Some(b'?') => {
                    self.pos += 1;
                    node = Node::Rep(Box::new(node), 0, Some(1));
                }
                Some(b'{') => {
                    let (m, mx) = self.parse_brace()?;
                    node = Node::Rep(Box::new(node), m, mx);
                }
                _ => break,
            }
        }
        Ok(node)
    }

    fn read_num(&mut self) -> Option<u64> {
        let start = self.pos;
        let mut v: u64 = 0;
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() {
                v = (v * 10 + (c - b'0') as u64).min(1_000_000);
                self.pos += 1;
            } else {
                break;
            }
        }
        if self.pos == start { None } else { Some(v) }
    }

    fn parse_brace(&mut self) -> R<(u32, Option<u32>)> {
        self.pos += 1; // '{'
        let m = self.read_num().ok_or(())?;
        let res: (u64, Option<u64>);
        match self.peek() {
            Some(b'}') => {
                self.pos += 1;
                res = (m, Some(m));
            }
            Some(b',') => {
                self.pos += 1;
                if self.peek() == Some(b'}') {
                    self.pos += 1;
                    res = (m, None);
                } else {
                    let n = self.read_num().ok_or(())?;
                    if self.peek() != Some(b'}') {
                        return Err(());
                    }
                    self.pos += 1;
                    res = (m, Some(n));
                }
            }
            _ => return Err(()),
        }
        let (m, mx) = res;
        if m > 100 {
            return Err(());
        }
        if let Some(n) = mx {
            if n > 100 || m > n {
                return Err(());
            }
        }
        Ok((m as u32, mx.map(|n| n as u32)))
    }

    fn escape(&mut self) -> R<u8> {
        // at backslash
        self.pos += 1;
        let c = self.peek().ok_or(())?;
        if !ESC.contains(&c) {
            return Err(());
        }
        self.pos += 1;
        Ok(c)
    }

    fn parse_atom(&mut self) -> R<Node> {
        match self.peek() {
            None => Err(()),
            Some(b'(') => {
                self.pos += 1;
                let r = self.parse_regex()?;
                if self.peek() != Some(b')') {
                    return Err(());
                }
                self.pos += 1;
                Ok(r)
            }
            Some(b'.') => {
                self.pos += 1;
                Ok(Node::Lit(ALL))
            }
            Some(b'\\') => {
                let c = self.escape()?;
                Ok(Node::Lit(bit(c)))
            }
            Some(b'[') => self.parse_class(),
            Some(b'*') | Some(b'+') | Some(b'?') | Some(b'{') | Some(b'}') | Some(b']') => Err(()),
            Some(c) => {
                self.pos += 1;
                Ok(Node::Lit(bit(c)))
            }
        }
    }

    fn class_char(&mut self) -> R<u8> {
        let c = self.peek().ok_or(())?;
        if c == b'\\' {
            self.escape()
        } else {
            self.pos += 1;
            Ok(c)
        }
    }

    fn parse_class(&mut self) -> R<Node> {
        self.pos += 1; // '['
        let mut neg = false;
        if self.peek() == Some(b'^') {
            neg = true;
            self.pos += 1;
        }
        let mut set: u128 = 0;
        let mut count = 0usize;
        loop {
            match self.peek() {
                None => return Err(()),
                Some(b']') => {
                    if count == 0 {
                        return Err(());
                    }
                    self.pos += 1;
                    break;
                }
                _ => {}
            }
            let x = self.class_char()?;
            if self.peek() == Some(b'-') && self.pos + 1 < self.s.len() && self.s[self.pos + 1] != b']' {
                self.pos += 1;
                let y = self.class_char()?;
                if x > y {
                    return Err(());
                }
                for c in x..=y {
                    set |= 1u128 << c;
                }
            } else {
                set |= 1u128 << x;
            }
            count += 1;
        }
        if neg {
            set = !set;
        }
        Ok(Node::Lit(set))
    }
}

fn parse_pattern(s: &[u8]) -> R<Node> {
    let mut p = Parser { s, pos: 0 };
    let r = p.parse_regex()?;
    if p.pos != s.len() {
        return Err(());
    }
    Ok(r)
}

fn count(n: &Node) -> u64 {
    match n {
        Node::Lit(_) => 1,
        Node::Cat(v) | Node::Alt(v) => v.iter().fold(0u64, |a, c| a.saturating_add(count(c))),
        Node::Rep(x, min, max) => {
            let c = count(x);
            let t = match max {
                Some(mx) => *mx as u64,
                None => *min as u64 + 1,
            };
            t.saturating_mul(c)
        }
    }
}

struct Frag {
    nullable: bool,
    first: Vec<u64>,
    last: Vec<u64>,
}

fn or_into(dst: &mut [u64], src: &[u64]) {
    for (d, s) in dst.iter_mut().zip(src) {
        *d |= *s;
    }
}

fn bits(v: &[u64]) -> Vec<usize> {
    let mut r = Vec::new();
    for (wi, &w) in v.iter().enumerate() {
        let mut x = w;
        while x != 0 {
            r.push(wi * 64 + x.trailing_zeros() as usize);
            x &= x - 1;
        }
    }
    r
}

struct Builder {
    w: usize,
    cs: Vec<u128>,
    follow: Vec<Vec<u64>>,
}

impl Builder {
    fn zero(&self) -> Vec<u64> {
        vec![0u64; self.w]
    }

    fn ident(&self) -> Frag {
        Frag { nullable: true, first: self.zero(), last: self.zero() }
    }

    fn cat(&mut self, a: Frag, b: Frag) -> Frag {
        for p in bits(&a.last) {
            or_into(&mut self.follow[p], &b.first);
        }
        let mut first = a.first.clone();
        if a.nullable {
            or_into(&mut first, &b.first);
        }
        let mut last = b.last.clone();
        if b.nullable {
            or_into(&mut last, &a.last);
        }
        Frag { nullable: a.nullable && b.nullable, first, last }
    }

    fn star(&mut self, f: Frag) -> Frag {
        for p in bits(&f.last) {
            or_into(&mut self.follow[p], &f.first);
        }
        Frag { nullable: true, first: f.first, last: f.last }
    }

    fn build(&mut self, n: &Node) -> Frag {
        match n {
            Node::Lit(cs) => {
                let id = self.cs.len();
                self.cs.push(*cs);
                self.follow.push(self.zero());
                let mut f = self.zero();
                f[id / 64] |= 1u64 << (id % 64);
                Frag { nullable: false, first: f.clone(), last: f }
            }
            Node::Cat(v) => {
                let mut acc = self.ident();
                for c in v {
                    let f = self.build(c);
                    acc = self.cat(acc, f);
                }
                acc
            }
            Node::Alt(v) => {
                let mut acc = Frag { nullable: false, first: self.zero(), last: self.zero() };
                for c in v {
                    let f = self.build(c);
                    acc.nullable |= f.nullable;
                    or_into(&mut acc.first, &f.first);
                    or_into(&mut acc.last, &f.last);
                }
                acc
            }
            Node::Rep(x, min, max) => {
                let mut acc = self.ident();
                for _ in 0..*min {
                    let f = self.build(x);
                    acc = self.cat(acc, f);
                }
                match max {
                    None => {
                        let f = self.build(x);
                        let s = self.star(f);
                        acc = self.cat(acc, s);
                    }
                    Some(mx) => {
                        for _ in *min..*mx {
                            let mut f = self.build(x);
                            f.nullable = true;
                            acc = self.cat(acc, f);
                        }
                    }
                }
                acc
            }
        }
    }
}

fn run(
    s: &[u8],
    f: &Frag,
    follow: &[Vec<u64>],
    m: &[Vec<u64>],
    w: usize,
    cur: &mut Vec<u64>,
    nxt: &mut Vec<u64>,
) -> bool {
    if s.is_empty() {
        return f.nullable;
    }
    let c0 = s[0] as usize;
    for i in 0..w {
        cur[i] = f.first[i] & m[c0][i];
    }
    for &ch in &s[1..] {
        if cur.iter().all(|&x| x == 0) {
            return false;
        }
        for x in nxt.iter_mut() {
            *x = 0;
        }
        for wi in 0..w {
            let mut x = cur[wi];
            while x != 0 {
                let t = x.trailing_zeros() as usize;
                x &= x - 1;
                let p = wi * 64 + t;
                or_into(&mut nxt[..], &follow[p]);
            }
        }
        let cm = &m[ch as usize];
        for i in 0..w {
            nxt[i] &= cm[i];
        }
        std::mem::swap(cur, nxt);
    }
    (0..w).any(|i| cur[i] & f.last[i] != 0)
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let mut lines: Vec<&[u8]> = data
        .split(|&b| b == b'\n')
        .map(|l| {
            if l.last() == Some(&b'\r') { &l[..l.len() - 1] } else { l }
        })
        .collect();
    if let Some(last) = lines.last() {
        if last.is_empty() {
            lines.pop();
        }
    }

    let mut out = String::new();
    let mut idx = 0usize;
    while idx < lines.len() {
        let pat = lines[idx];
        idx += 1;
        if idx >= lines.len() {
            break;
        }
        let k: usize = std::str::from_utf8(lines[idx])
            .unwrap_or("0")
            .trim()
            .parse()
            .unwrap_or(0);
        idx += 1;
        let end = (idx + k).min(lines.len());
        let subs = &lines[idx..end];
        idx += k;

        match parse_pattern(pat) {
            Err(_) => {
                out.push_str("INVALID\n");
            }
            Ok(node) => {
                if k == 0 {
                    continue;
                }
                let w = std::cmp::max(1, (count(&node) as usize + 63) / 64);
                let mut b = Builder { w, cs: Vec::new(), follow: Vec::new() };
                let root = b.build(&node);
                let n = b.cs.len();
                let mut mtab = vec![vec![0u64; w]; 256];
                for p in 0..n {
                    for c in 0..128usize {
                        if (b.cs[p] >> c) & 1 == 1 {
                            mtab[c][p / 64] |= 1u64 << (p % 64);
                        }
                    }
                }
                let mut cur = vec![0u64; w];
                let mut nxt = vec![0u64; w];
                for s in subs {
                    let ok = run(s, &root, &b.follow, &mtab, w, &mut cur, &mut nxt);
                    out.push_str(if ok { "YES\n" } else { "NO\n" });
                }
            }
        }
    }

    io::stdout().write_all(out.as_bytes()).unwrap();
}
```