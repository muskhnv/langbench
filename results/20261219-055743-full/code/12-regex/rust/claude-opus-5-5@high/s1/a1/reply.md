Approach: parse and validate each pattern, then build a Glushkov position automaton, which has no epsilon transitions, and simulate it with bitsets. Because it tracks the set of reachable positions rather than backtracking, inputs like `(a*)*b` cannot cause exponential time.

**Parsing.** A recursive-descent parser follows the grammar directly and rejects the pattern as soon as any rule is broken. Each class becomes a 128-bit character mask.

**Building the automaton.** Every character-matching atom (literal, escape, `.`, class) gets its own position. Bounded repeats `X{m,n}` are expanded by building fresh copies of `X`. For each subexpression the builder records:
- whether it matches the empty string,
- its *first* set (positions that can match the first character),
- its *last* set (positions that can match the final character).

Concatenation and loops add *follow* edges from the last set of one part to the first set of the next. All sets are bitsets.

**Avoiding blow-up from empty repeats.** Subexpressions with no positions, such as `(){0,100}{0,100}`, always match exactly the empty string. They are therefore never expanded, so the repeat counts cannot multiply into millions of empty copies.

**Matching.**
- The empty subject matches exactly when the whole pattern is nullable.
- Otherwise, the first character starts from `first ∩ mask[c]`.
- Each later character takes the union of the follow rows of the active positions, then ANDs it with `mask[c]`.
- The subject matches if the final active set intersects *last*.
- Cost per character is about (size × size / 64) word operations, which fits the stated limits.

```rust
use std::io::{self, Read, Write};

enum Node {
    Set(u128),
    Concat(Vec<Node>),
    Alt(Vec<Node>),
    Star(Box<Node>),
    Plus(Box<Node>),
    Opt(Box<Node>),
    Rep(Box<Node>, u64, Option<u64>),
}

fn is_esc(c: u8) -> bool {
    b"\\.[]()|*+?{}^-".contains(&c)
}

struct Parser<'a> {
    s: &'a [u8],
    i: usize,
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.i).copied()
    }
    fn regex(&mut self) -> Result<Node, ()> {
        let mut br = vec![self.branch()?];
        while self.peek() == Some(b'|') {
            self.i += 1;
            br.push(self.branch()?);
        }
        if br.len() == 1 { Ok(br.pop().unwrap()) } else { Ok(Node::Alt(br)) }
    }
    fn branch(&mut self) -> Result<Node, ()> {
        let mut v = Vec::new();
        loop {
            match self.peek() {
                None | Some(b'|') | Some(b')') => break,
                _ => v.push(self.piece()?),
            }
        }
        if v.len() == 1 { Ok(v.pop().unwrap()) } else { Ok(Node::Concat(v)) }
    }
    fn num(&mut self) -> Result<u64, ()> {
        let st = self.i;
        let mut v: u64 = 0;
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() {
                v = (v * 10 + (c - b'0') as u64).min(1000);
                self.i += 1;
            } else {
                break;
            }
        }
        if self.i == st { Err(()) } else { Ok(v) }
    }
    fn piece(&mut self) -> Result<Node, ()> {
        let mut a = self.atom()?;
        loop {
            match self.peek() {
                Some(b'*') => { self.i += 1; a = Node::Star(Box::new(a)); }
                Some(b'+') => { self.i += 1; a = Node::Plus(Box::new(a)); }
                Some(b'?') => { self.i += 1; a = Node::Opt(Box::new(a)); }
                Some(b'{') => {
                    self.i += 1;
                    let m = self.num()?;
                    let n;
                    match self.peek() {
                        Some(b'}') => { self.i += 1; n = Some(m); }
                        Some(b',') => {
                            self.i += 1;
                            if self.peek() == Some(b'}') {
                                self.i += 1;
                                n = None;
                            } else {
                                let x = self.num()?;
                                if self.peek() != Some(b'}') { return Err(()); }
                                self.i += 1;
                                n = Some(x);
                            }
                        }
                        _ => return Err(()),
                    }
                    if m > 100 { return Err(()); }
                    if let Some(x) = n {
                        if x > 100 || m > x { return Err(()); }
                    }
                    a = Node::Rep(Box::new(a), m, n);
                }
                _ => break,
            }
        }
        Ok(a)
    }
    fn class_char(&mut self) -> Result<u8, ()> {
        match self.peek() {
            None => Err(()),
            Some(b'\\') => {
                self.i += 1;
                match self.peek() {
                    Some(c) if is_esc(c) => { self.i += 1; Ok(c) }
                    _ => Err(()),
                }
            }
            Some(c) => { self.i += 1; Ok(c) }
        }
    }
    fn atom(&mut self) -> Result<Node, ()> {
        let c = self.peek().ok_or(())?;
        match c {
            b'(' => {
                self.i += 1;
                let r = self.regex()?;
                if self.peek() != Some(b')') { return Err(()); }
                self.i += 1;
                Ok(r)
            }
            b'.' => { self.i += 1; Ok(Node::Set(!0u128)) }
            b'\\' => {
                self.i += 1;
                match self.peek() {
                    Some(c) if is_esc(c) => { self.i += 1; Ok(Node::Set(1u128 << c)) }
                    _ => Err(()),
                }
            }
            b'[' => {
                self.i += 1;
                let mut neg = false;
                if self.peek() == Some(b'^') { neg = true; self.i += 1; }
                let mut mask: u128 = 0;
                let mut items = 0;
                loop {
                    match self.peek() {
                        None => return Err(()),
                        Some(b']') => { self.i += 1; break; }
                        _ => {}
                    }
                    let x = self.class_char()?;
                    items += 1;
                    if self.peek() == Some(b'-') {
                        match self.s.get(self.i + 1).copied() {
                            Some(b']') | None => { mask |= 1u128 << x; }
                            Some(_) => {
                                self.i += 1;
                                let y = self.class_char()?;
                                if x > y { return Err(()); }
                                for ch in x..=y { mask |= 1u128 << ch; }
                            }
                        }
                    } else {
                        mask |= 1u128 << x;
                    }
                }
                if items == 0 { return Err(()); }
                if neg { mask = !mask; }
                Ok(Node::Set(mask))
            }
            b'*' | b'+' | b'?' | b'{' | b'}' | b']' | b')' | b'|' => Err(()),
            _ => { self.i += 1; Ok(Node::Set(1u128 << c)) }
        }
    }
}

fn count(n: &Node) -> u64 {
    match n {
        Node::Set(_) => 1,
        Node::Concat(v) | Node::Alt(v) => v.iter().fold(0u64, |a, x| a.saturating_add(count(x))),
        Node::Star(x) | Node::Plus(x) | Node::Opt(x) => count(x),
        Node::Rep(x, m, n) => {
            let c = count(x);
            if c == 0 { 0 } else {
                let k = m + match n { Some(nn) => nn - m, None => 1 };
                c.saturating_mul(k)
            }
        }
    }
}

struct Frag {
    nullable: bool,
    first: Vec<u64>,
    last: Vec<u64>,
}

struct Builder {
    w: usize,
    follow: Vec<u64>,
    masks: Vec<u128>,
}

impl Builder {
    fn eps(&self) -> Frag {
        Frag { nullable: true, first: vec![0; self.w], last: vec![0; self.w] }
    }
    fn link(&mut self, last: &[u64], first: &[u64]) {
        if first.iter().all(|&x| x == 0) { return; }
        let w = self.w;
        for (wi, &word) in last.iter().enumerate() {
            let mut b = word;
            while b != 0 {
                let t = b.trailing_zeros() as usize;
                b &= b - 1;
                let p = wi * 64 + t;
                let row = &mut self.follow[p * w..(p + 1) * w];
                for j in 0..w { row[j] |= first[j]; }
            }
        }
    }
    fn concat(&mut self, a: Frag, b: Frag) -> Frag {
        self.link(&a.last, &b.first);
        let mut first = a.first;
        if a.nullable { for j in 0..self.w { first[j] |= b.first[j]; } }
        let mut last = b.last;
        if b.nullable { for j in 0..self.w { last[j] |= a.last[j]; } }
        Frag { nullable: a.nullable && b.nullable, first, last }
    }
    fn build(&mut self, n: &Node) -> Frag {
        match n {
            Node::Set(m) => {
                let p = self.masks.len();
                self.masks.push(*m);
                let mut f = self.eps();
                f.nullable = false;
                f.first[p / 64] |= 1u64 << (p % 64);
                f.last[p / 64] |= 1u64 << (p % 64);
                f
            }
            Node::Concat(v) => {
                let mut acc = self.eps();
                for x in v {
                    let f = self.build(x);
                    acc = self.concat(acc, f);
                }
                acc
            }
            Node::Alt(v) => {
                let mut acc = self.eps();
                acc.nullable = false;
                for x in v {
                    let f = self.build(x);
                    acc.nullable |= f.nullable;
                    for j in 0..self.w {
                        acc.first[j] |= f.first[j];
                        acc.last[j] |= f.last[j];
                    }
                }
                acc
            }
            Node::Star(x) | Node::Plus(x) => {
                let mut f = self.build(x);
                let last = f.last.clone();
                let first = f.first.clone();
                self.link(&last, &first);
                if let Node::Star(_) = n { f.nullable = true; }
                f
            }
            Node::Opt(x) => {
                let mut f = self.build(x);
                f.nullable = true;
                f
            }
            Node::Rep(x, m, nn) => {
                if count(x) == 0 { return self.eps(); }
                let mut acc = self.eps();
                for _ in 0..*m {
                    let f = self.build(x);
                    acc = self.concat(acc, f);
                }
                match nn {
                    None => {
                        let mut f = self.build(x);
                        let last = f.last.clone();
                        let first = f.first.clone();
                        self.link(&last, &first);
                        f.nullable = true;
                        acc = self.concat(acc, f);
                    }
                    Some(nv) => {
                        for _ in 0..(nv - m) {
                            let mut f = self.build(x);
                            f.nullable = true;
                            acc = self.concat(acc, f);
                        }
                    }
                }
                acc
            }
        }
    }
}

fn run() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let mut lines: Vec<&[u8]> = data.split(|&c| c == b'\n').collect();
    if data.last() == Some(&b'\n') { lines.pop(); }
    let mut out = String::new();
    let mut idx = 0;
    while idx + 1 < lines.len() + 1 && idx < lines.len() {
        let pat = lines[idx];
        let k: usize = if idx + 1 < lines.len() {
            std::str::from_utf8(lines[idx + 1]).unwrap().trim().parse().unwrap_or(0)
        } else { 0 };
        let subs_start = idx + 2;
        let subs_end = (subs_start + k).min(lines.len());
        idx = subs_start + k;
        let mut p = Parser { s: pat, i: 0 };
        let res = p.regex();
        let node = match res {
            Ok(n) if p.i == pat.len() => n,
            _ => { out.push_str("INVALID\n"); continue; }
        };
        let npos = count(&node).min(1_000_000) as usize;
        let w = (npos + 63) / 64;
        let w = w.max(1);
        let mut b = Builder { w, follow: vec![0; w * 64 * w], masks: Vec::new() };
        let f = b.build(&node);
        let np = b.masks.len();
        let mut cm = vec![0u64; 128 * w];
        for (p, &m) in b.masks.iter().enumerate() {
            for c in 0..128 {
                if (m >> c) & 1 == 1 {
                    cm[c * w + p / 64] |= 1u64 << (p % 64);
                }
            }
        }
        let _ = np;
        let mut cur = vec![0u64; w];
        let mut nxt = vec![0u64; w];
        for si in subs_start..subs_end {
            let s = lines[si];
            let ok;
            if s.is_empty() {
                ok = f.nullable;
            } else {
                let c0 = (s[0] & 127) as usize;
                let mut any = false;
                for j in 0..w { cur[j] = f.first[j] & cm[c0 * w + j]; any |= cur[j] != 0; }
                if any {
                    for &ch in &s[1..] {
                        let c = (ch & 127) as usize;
                        for j in 0..w { nxt[j] = 0; }
                        for wi in 0..w {
                            let mut bb = cur[wi];
                            while bb != 0 {
                                let t = bb.trailing_zeros() as usize;
                                bb &= bb - 1;
                                let p = wi * 64 + t;
                                let row = &b.follow[p * w..(p + 1) * w];
                                for j in 0..w { nxt[j] |= row[j]; }
                            }
                        }
                        any = false;
                        let mrow = &cm[c * w..(c + 1) * w];
                        for j in 0..w { cur[j] = nxt[j] & mrow[j]; any |= cur[j] != 0; }
                        if !any { break; }
                    }
                }
                ok = any && (0..w).any(|j| cur[j] & f.last[j] != 0);
            }
            out.push_str(if ok { "YES\n" } else { "NO\n" });
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}

fn main() {
    let t = std::thread::Builder::new().stack_size(256 << 20).spawn(run).unwrap();
    t.join().unwrap();
}
```