The matcher is a Glushkov position automaton simulated with bitsets, so it never backtracks.

**Parsing and validation.** A recursive-descent parser follows the grammar exactly. Any deviation makes the pattern `INVALID`:
- a stray `)`, `}` or `]`;
- a quantifier with nothing to repeat;
- a malformed `{…}` or a bound above 100;
- a bad or trailing escape;
- an empty or unterminated class, or a reversed range.

Bounds are capped while reading digits, so huge numbers cannot overflow.

**Building the automaton.**
- Each class, dot, literal or escape becomes a numbered *position* with a 128-bit mask of the characters it accepts.
- Building a node returns its `first` set, its `last` set and whether it is nullable. Concatenation and loops add entries to each position's `follow` bitset.
- `X{m,n}` is expanded into `m` plain copies and `n-m` optional copies. `X{m,}` is `m-1` plain copies followed by one looping copy (`X*` when `m = 0`), and `X+` is a single looping copy. These denote the same languages as the specified rewriting and never use more positions, so size stays at most 1000.
- Positions inside a subtree are contiguous, so updates only touch that subtree's words.
- A group with `k = 0` is only validated; no automaton is built.

**Matching.** The active set starts as `first ∩ mask[c0]`. For each later character it becomes `(∪ follow[p] over active p) ∩ mask[c]`. The subject matches if the final set meets `last`, or, for an empty subject, if the pattern is nullable.

The cost per character is at most size × ⌈size/64⌉ words. With the stated limits that totals about 3.2·10⁷ word operations. Construction is linear in the expanded pattern, up to small bitset factors.

```rust
use std::io::{self, Read, Write};

enum Node {
    Set(u128),
    Cat(Vec<Node>),
    Alt(Vec<Node>),
    Rep(Box<Node>, u32, Option<u32>),
}

const ESC: &[u8] = b"\\.[]()|*+?{}^-";

struct P<'a> {
    s: &'a [u8],
    pos: usize,
}

impl<'a> P<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.pos).copied()
    }
    fn regex(&mut self) -> Result<Node, ()> {
        let mut br = vec![self.branch()?];
        while self.peek() == Some(b'|') {
            self.pos += 1;
            br.push(self.branch()?);
        }
        if br.len() == 1 {
            Ok(br.pop().unwrap())
        } else {
            Ok(Node::Alt(br))
        }
    }
    fn branch(&mut self) -> Result<Node, ()> {
        let mut items = vec![];
        loop {
            match self.peek() {
                None | Some(b'|') | Some(b')') => break,
                _ => items.push(self.piece()?),
            }
        }
        Ok(Node::Cat(items))
    }
    fn num(&mut self) -> Result<u32, ()> {
        let mut v: u32 = 0;
        let mut cnt = 0;
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() {
                v = v * 10 + (c - b'0') as u32;
                if v > 101 {
                    v = 101;
                }
                cnt += 1;
                self.pos += 1;
            } else {
                break;
            }
        }
        if cnt == 0 {
            return Err(());
        }
        Ok(v)
    }
    fn piece(&mut self) -> Result<Node, ()> {
        let mut a = self.atom()?;
        loop {
            match self.peek() {
                Some(b'*') => {
                    self.pos += 1;
                    a = Node::Rep(Box::new(a), 0, None);
                }
                Some(b'+') => {
                    self.pos += 1;
                    a = Node::Rep(Box::new(a), 1, None);
                }
                Some(b'?') => {
                    self.pos += 1;
                    a = Node::Rep(Box::new(a), 0, Some(1));
                }
                Some(b'{') => {
                    self.pos += 1;
                    let m = self.num()?;
                    if m > 100 {
                        return Err(());
                    }
                    match self.peek() {
                        Some(b'}') => {
                            self.pos += 1;
                            a = Node::Rep(Box::new(a), m, Some(m));
                        }
                        Some(b',') => {
                            self.pos += 1;
                            if self.peek() == Some(b'}') {
                                self.pos += 1;
                                a = Node::Rep(Box::new(a), m, None);
                            } else {
                                let n = self.num()?;
                                if n > 100 || m > n {
                                    return Err(());
                                }
                                if self.peek() != Some(b'}') {
                                    return Err(());
                                }
                                self.pos += 1;
                                a = Node::Rep(Box::new(a), m, Some(n));
                            }
                        }
                        _ => return Err(()),
                    }
                }
                _ => break,
            }
        }
        Ok(a)
    }
    fn class_char(&mut self) -> Result<u8, ()> {
        let c = self.peek().ok_or(())?;
        if c == b'\\' {
            let d = *self.s.get(self.pos + 1).ok_or(())?;
            if !ESC.contains(&d) {
                return Err(());
            }
            self.pos += 2;
            Ok(d)
        } else {
            self.pos += 1;
            Ok(c)
        }
    }
    fn atom(&mut self) -> Result<Node, ()> {
        let c = self.peek().ok_or(())?;
        match c {
            b'(' => {
                self.pos += 1;
                let r = self.regex()?;
                if self.peek() != Some(b')') {
                    return Err(());
                }
                self.pos += 1;
                Ok(r)
            }
            b'.' => {
                self.pos += 1;
                Ok(Node::Set(!0u128))
            }
            b'\\' => {
                let d = *self.s.get(self.pos + 1).ok_or(())?;
                if !ESC.contains(&d) {
                    return Err(());
                }
                self.pos += 2;
                Ok(Node::Set(1u128 << d))
            }
            b'[' => {
                self.pos += 1;
                let mut neg = false;
                if self.peek() == Some(b'^') {
                    neg = true;
                    self.pos += 1;
                }
                let mut mask: u128 = 0;
                let mut count = 0;
                loop {
                    let c = self.peek().ok_or(())?;
                    if c == b']' {
                        self.pos += 1;
                        break;
                    }
                    let x = self.class_char()?;
                    if self.peek() == Some(b'-')
                        && self.pos + 1 < self.s.len()
                        && self.s[self.pos + 1] != b']'
                    {
                        self.pos += 1;
                        let y = self.class_char()?;
                        if x > y {
                            return Err(());
                        }
                        for ch in x..=y {
                            mask |= 1u128 << ch;
                        }
                    } else {
                        mask |= 1u128 << x;
                    }
                    count += 1;
                }
                if count == 0 {
                    return Err(());
                }
                if neg {
                    mask = !mask;
                }
                Ok(Node::Set(mask))
            }
            b'*' | b'+' | b'?' | b'{' | b'}' | b']' | b')' | b'|' => Err(()),
            _ => {
                self.pos += 1;
                Ok(Node::Set(1u128 << c))
            }
        }
    }
}

fn count(n: &Node) -> u64 {
    match n {
        Node::Set(_) => 1,
        Node::Cat(v) | Node::Alt(v) => v.iter().fold(0u64, |a, x| a.saturating_add(count(x))),
        Node::Rep(x, m, mx) => {
            let c = count(x);
            match mx {
                None => c.saturating_mul(*m as u64 + 1),
                Some(n) => c.saturating_mul(*n as u64),
            }
        }
    }
}

struct Info {
    first: Vec<u64>,
    last: Vec<u64>,
    nullable: bool,
    lo: usize,
    hi: usize,
}

struct B {
    nw: usize,
    npos: usize,
    follow: Vec<u64>,
    cls: Vec<u128>,
}

impl B {
    fn empty(&self) -> Info {
        Info {
            first: vec![0; self.nw],
            last: vec![0; self.nw],
            nullable: true,
            lo: self.npos,
            hi: self.npos,
        }
    }
    fn wr(i: &Info) -> (usize, usize) {
        if i.lo == i.hi {
            (1, 0)
        } else {
            (i.lo / 64, (i.hi - 1) / 64)
        }
    }
    fn link(&mut self, from: &Info, to: &Info) {
        let (a0, a1) = Self::wr(from);
        let (b0, b1) = Self::wr(to);
        if a0 > a1 || b0 > b1 {
            return;
        }
        let nw = self.nw;
        for w in a0..=a1 {
            let mut bits = from.last[w];
            while bits != 0 {
                let t = bits.trailing_zeros() as usize;
                bits &= bits - 1;
                let p = w * 64 + t;
                let row = &mut self.follow[p * nw..(p + 1) * nw];
                for x in b0..=b1 {
                    row[x] |= to.first[x];
                }
            }
        }
    }
    fn cat(&mut self, a: Info, b: Info) -> Info {
        self.link(&a, &b);
        let mut first = a.first.clone();
        if a.nullable {
            for w in 0..self.nw {
                first[w] |= b.first[w];
            }
        }
        let mut last = b.last.clone();
        if b.nullable {
            for w in 0..self.nw {
                last[w] |= a.last[w];
            }
        }
        Info {
            first,
            last,
            nullable: a.nullable && b.nullable,
            lo: a.lo,
            hi: b.hi,
        }
    }
    fn build(&mut self, n: &Node) -> Info {
        match n {
            Node::Set(m) => {
                let p = self.npos;
                self.npos += 1;
                self.cls.push(*m);
                let mut f = vec![0u64; self.nw];
                f[p / 64] |= 1u64 << (p % 64);
                Info {
                    first: f.clone(),
                    last: f,
                    nullable: false,
                    lo: p,
                    hi: p + 1,
                }
            }
            Node::Cat(v) => {
                let mut acc = self.empty();
                for c in v {
                    let y = self.build(c);
                    acc = self.cat(acc, y);
                }
                acc
            }
            Node::Alt(v) => {
                let mut acc = self.empty();
                acc.nullable = false;
                for c in v {
                    let y = self.build(c);
                    for w in 0..self.nw {
                        acc.first[w] |= y.first[w];
                        acc.last[w] |= y.last[w];
                    }
                    acc.nullable |= y.nullable;
                }
                acc.hi = self.npos;
                acc
            }
            Node::Rep(x, m, mx) => {
                let mut acc = self.empty();
                match mx {
                    None => {
                        let plain = if *m == 0 { 0 } else { *m - 1 };
                        for _ in 0..plain {
                            let y = self.build(x);
                            acc = self.cat(acc, y);
                        }
                        let mut y = self.build(x);
                        // loop
                        let yy = Info {
                            first: y.first.clone(),
                            last: y.last.clone(),
                            nullable: y.nullable,
                            lo: y.lo,
                            hi: y.hi,
                        };
                        self.link(&yy, &yy);
                        if *m == 0 {
                            y.nullable = true;
                        }
                        acc = self.cat(acc, y);
                    }
                    Some(n) => {
                        for _ in 0..*m {
                            let y = self.build(x);
                            acc = self.cat(acc, y);
                        }
                        for _ in *m..*n {
                            let mut y = self.build(x);
                            y.nullable = true;
                            acc = self.cat(acc, y);
                        }
                    }
                }
                acc
            }
        }
    }
}

fn run() {
    let mut inp = Vec::new();
    io::stdin().read_to_end(&mut inp).unwrap();
    let mut lines: Vec<&[u8]> = inp.split(|&c| c == b'\n').collect();
    if let Some(l) = lines.last() {
        if l.is_empty() {
            lines.pop();
        }
    }
    let lines: Vec<&[u8]> = lines
        .into_iter()
        .map(|l| if l.last() == Some(&b'\r') { &l[..l.len() - 1] } else { l })
        .collect();
    let mut out = String::new();
    let mut idx = 0;
    while idx < lines.len() {
        let pat = lines[idx];
        idx += 1;
        if idx >= lines.len() {
            break;
        }
        let k: usize = std::str::from_utf8(lines[idx]).unwrap().trim().parse().unwrap_or(0);
        idx += 1;
        let subs = &lines[idx..(idx + k).min(lines.len())];
        idx += k;
        let mut p = P { s: pat, pos: 0 };
        let res = p.regex();
        let node = match res {
            Ok(n) if p.pos == pat.len() => n,
            _ => {
                out.push_str("INVALID\n");
                continue;
            }
        };
        if k == 0 {
            continue;
        }
        let size = count(&node).min(1_000_000) as usize;
        let nw = (size + 63) / 64;
        let nw = nw.max(1);
        let mut b = B {
            nw,
            npos: 0,
            follow: vec![0; size.max(1) * nw],
            cls: Vec::new(),
        };
        let root = b.build(&node);
        let npos = b.npos;
        // char masks
        let mut masks = vec![0u64; 128 * nw];
        for (pidx, &m) in b.cls.iter().enumerate() {
            for c in 0..128usize {
                if (m >> c) & 1 == 1 {
                    masks[c * nw + pidx / 64] |= 1u64 << (pidx % 64);
                }
            }
        }
        let _ = npos;
        let mut s = vec![0u64; nw];
        let mut t = vec![0u64; nw];
        for sub in subs {
            if sub.is_empty() {
                out.push_str(if root.nullable { "YES\n" } else { "NO\n" });
                continue;
            }
            let c0 = (sub[0] & 127) as usize;
            let mut any = false;
            for w in 0..nw {
                s[w] = root.first[w] & masks[c0 * nw + w];
                any |= s[w] != 0;
            }
            if any {
                for &ch in &sub[1..] {
                    let c = (ch & 127) as usize;
                    for w in 0..nw {
                        t[w] = 0;
                    }
                    for w in 0..nw {
                        let mut bits = s[w];
                        while bits != 0 {
                            let tz = bits.trailing_zeros() as usize;
                            bits &= bits - 1;
                            let p = w * 64 + tz;
                            let row = &b.follow[p * nw..(p + 1) * nw];
                            for x in 0..nw {
                                t[x] |= row[x];
                            }
                        }
                    }
                    any = false;
                    for w in 0..nw {
                        s[w] = t[w] & masks[c * nw + w];
                        any |= s[w] != 0;
                    }
                    if !any {
                        break;
                    }
                }
            }
            let mut ok = false;
            if any {
                for w in 0..nw {
                    if s[w] & root.last[w] != 0 {
                        ok = true;
                        break;
                    }
                }
            }
            out.push_str(if ok { "YES\n" } else { "NO\n" });
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}

fn main() {
    let h = std::thread::Builder::new()
        .stack_size(256 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    h.join().unwrap();
}
```