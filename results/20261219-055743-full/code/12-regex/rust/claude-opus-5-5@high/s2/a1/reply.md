The approach has three parts: a recursive-descent parser that also checks validity, a Glushkov position automaton (no epsilon transitions), and a bitset simulation.

**Parsing.** A recursive-descent parser follows the grammar directly and rejects every invalid case:
- a quantifier with nothing to repeat, and a stray `}`, `]` or `)`;
- a malformed bound or a bound above 100, and `{m,n}` with `m > n` (digits are capped while reading, so huge numbers don't overflow);
- a bad or trailing escape;
- an empty class, an unterminated class, or a reversed range.

**Automaton construction.** The parsed tree is turned into a position automaton.
- Every literal, escape, dot or class becomes one position that carries a 128-bit character mask. The problem guarantees at most 1,000 positions.
- Counted repetitions are expanded exactly as the size rule describes: `X{m,n}` builds `m` copies of `X` and `n−m` optional copies, and `X{m,}` builds `m` copies followed by a starred copy.
- Each fragment tracks whether it can match the empty string, its set of first positions and its set of last positions. A follow set is kept for every position.
- Joining `X` then `Y` adds `first(Y)` to the follow set of every last position of `X`. A star adds `first(X)` to the follow set of every last position of `X`.

**Matching.** The current state is the set of positions just matched, stored as a 1024-bit bitset. For each character:
- the next state is the union of the follow sets of the active positions, or `first` at the start;
- that union is intersected with a precomputed per-character mask of the positions that accept the character.

This costs O(size²/64) per character, which fits the stated `(size+1) × length` budget, and it is immune to exponential backtracking. If the state becomes empty, matching stops early with `NO`. Patterns with `k = 0` are only checked for validity, not compiled.

**Accepting.** At the end the subject matches if the active set meets `last`. For the empty subject, the answer is whether the whole pattern can match the empty string.

```rust
use std::io::{self, Read, Write};

const W: usize = 16;
type BS = [u64; W];

enum Node {
    Set(u128),
    Concat(Vec<Node>),
    Alt(Vec<Node>),
    Repeat(Box<Node>, u32, Option<u32>),
}

struct P<'a> {
    s: &'a [u8],
    i: usize,
}

const ESC: &[u8] = b"\\.[]()|*+?{}^-";

impl<'a> P<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.i).copied()
    }
    fn regex(&mut self) -> Result<Node, ()> {
        let mut alts = vec![self.branch()?];
        while self.peek() == Some(b'|') {
            self.i += 1;
            alts.push(self.branch()?);
        }
        if alts.len() == 1 {
            Ok(alts.pop().unwrap())
        } else {
            Ok(Node::Alt(alts))
        }
    }
    fn branch(&mut self) -> Result<Node, ()> {
        let mut pieces = vec![];
        loop {
            match self.peek() {
                None | Some(b'|') | Some(b')') => break,
                _ => pieces.push(self.piece()?),
            }
        }
        Ok(Node::Concat(pieces))
    }
    fn num(&mut self) -> Result<u32, ()> {
        let st = self.i;
        let mut v: u32 = 0;
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() {
                v = (v * 10 + (c - b'0') as u32).min(1000);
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
                Some(b'*') => {
                    self.i += 1;
                    a = Node::Repeat(Box::new(a), 0, None);
                }
                Some(b'+') => {
                    self.i += 1;
                    a = Node::Repeat(Box::new(a), 1, None);
                }
                Some(b'?') => {
                    self.i += 1;
                    a = Node::Repeat(Box::new(a), 0, Some(1));
                }
                Some(b'{') => {
                    self.i += 1;
                    let m = self.num()?;
                    if m > 100 {
                        return Err(());
                    }
                    match self.peek() {
                        Some(b'}') => {
                            self.i += 1;
                            a = Node::Repeat(Box::new(a), m, Some(m));
                        }
                        Some(b',') => {
                            self.i += 1;
                            if self.peek() == Some(b'}') {
                                self.i += 1;
                                a = Node::Repeat(Box::new(a), m, None);
                            } else {
                                let n = self.num()?;
                                if n > 100 || m > n {
                                    return Err(());
                                }
                                if self.peek() != Some(b'}') {
                                    return Err(());
                                }
                                self.i += 1;
                                a = Node::Repeat(Box::new(a), m, Some(n));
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
    fn esc(&mut self) -> Result<u8, ()> {
        // at '\\'
        self.i += 1;
        match self.peek() {
            Some(c) if ESC.contains(&c) => {
                self.i += 1;
                Ok(c)
            }
            _ => Err(()),
        }
    }
    fn class_char(&mut self) -> Result<u8, ()> {
        match self.peek() {
            None => Err(()),
            Some(b'\\') => self.esc(),
            Some(c) => {
                self.i += 1;
                Ok(c)
            }
        }
    }
    fn atom(&mut self) -> Result<Node, ()> {
        let c = match self.peek() {
            None => return Err(()),
            Some(c) => c,
        };
        match c {
            b'(' => {
                self.i += 1;
                let r = self.regex()?;
                if self.peek() != Some(b')') {
                    return Err(());
                }
                self.i += 1;
                Ok(r)
            }
            b'.' => {
                self.i += 1;
                Ok(Node::Set(!0u128 >> 0))
            }
            b'\\' => {
                let c = self.esc()?;
                Ok(Node::Set(1u128 << c))
            }
            b'[' => {
                self.i += 1;
                let mut neg = false;
                if self.peek() == Some(b'^') {
                    neg = true;
                    self.i += 1;
                }
                let mut set: u128 = 0;
                let mut cnt = 0;
                loop {
                    match self.peek() {
                        None => return Err(()),
                        Some(b']') => {
                            self.i += 1;
                            break;
                        }
                        _ => {}
                    }
                    let x = self.class_char()?;
                    cnt += 1;
                    if self.peek() == Some(b'-')
                        && self.s.get(self.i + 1).copied() != Some(b']')
                        && self.i + 1 < self.s.len()
                    {
                        self.i += 1;
                        let y = self.class_char()?;
                        if x > y {
                            return Err(());
                        }
                        for ch in x..=y {
                            set |= 1u128 << ch;
                        }
                    } else if self.peek() == Some(b'-') && self.i + 1 >= self.s.len() {
                        return Err(());
                    } else {
                        set |= 1u128 << x;
                    }
                }
                if cnt == 0 {
                    return Err(());
                }
                if neg {
                    set = !set;
                }
                Ok(Node::Set(set))
            }
            b'*' | b'+' | b'?' | b'{' | b'}' | b']' | b')' | b'|' => Err(()),
            c => {
                self.i += 1;
                Ok(Node::Set(1u128 << c))
            }
        }
    }
}

#[derive(Clone, Copy)]
struct Frag {
    first: BS,
    last: BS,
    nullable: bool,
}

struct B {
    follow: Vec<BS>,
    masks: Vec<u128>,
}

fn empty_frag() -> Frag {
    Frag { first: [0; W], last: [0; W], nullable: true }
}

fn or_into(a: &mut BS, b: &BS) {
    for w in 0..W {
        a[w] |= b[w];
    }
}

impl B {
    fn link(&mut self, last: &BS, first: &BS) {
        if first.iter().all(|&x| x == 0) {
            return;
        }
        for w in 0..W {
            let mut x = last[w];
            while x != 0 {
                let t = x.trailing_zeros() as usize;
                x &= x - 1;
                let p = w * 64 + t;
                or_into(&mut self.follow[p], first);
            }
        }
    }
    fn concat(&mut self, a: Frag, b: Frag) -> Frag {
        self.link(&a.last, &b.first);
        let mut first = a.first;
        if a.nullable {
            or_into(&mut first, &b.first);
        }
        let mut last = b.last;
        if b.nullable {
            or_into(&mut last, &a.last);
        }
        Frag { first, last, nullable: a.nullable && b.nullable }
    }
    fn build(&mut self, n: &Node) -> Frag {
        match n {
            Node::Set(m) => {
                let p = self.masks.len();
                self.masks.push(*m);
                self.follow.push([0; W]);
                let mut f = empty_frag();
                f.first[p / 64] |= 1u64 << (p % 64);
                f.last = f.first;
                f.nullable = false;
                f
            }
            Node::Concat(v) => {
                let mut r = empty_frag();
                for c in v {
                    let f = self.build(c);
                    r = self.concat(r, f);
                }
                r
            }
            Node::Alt(v) => {
                let mut r = Frag { first: [0; W], last: [0; W], nullable: false };
                for c in v {
                    let f = self.build(c);
                    or_into(&mut r.first, &f.first);
                    or_into(&mut r.last, &f.last);
                    r.nullable |= f.nullable;
                }
                r
            }
            Node::Repeat(c, mn, mx) => {
                let mut r = empty_frag();
                for _ in 0..*mn {
                    let f = self.build(c);
                    r = self.concat(r, f);
                }
                match mx {
                    None => {
                        let mut f = self.build(c);
                        let (l, fi) = (f.last, f.first);
                        self.link(&l, &fi);
                        f.nullable = true;
                        r = self.concat(r, f);
                    }
                    Some(n) => {
                        for _ in *mn..*n {
                            let mut f = self.build(c);
                            f.nullable = true;
                            r = self.concat(r, f);
                        }
                    }
                }
                r
            }
        }
    }
}

fn run() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let mut lines: Vec<&[u8]> = data.split(|&c| c == b'\n').collect();
    if let Some(l) = lines.last() {
        if l.is_empty() {
            lines.pop();
        }
    }
    let lines: Vec<&[u8]> = lines
        .into_iter()
        .map(|l| if l.last() == Some(&b'\r') { &l[..l.len() - 1] } else { l })
        .collect();
    let mut out = Vec::new();
    let mut idx = 0;
    while idx + 1 < lines.len() + 1 && idx < lines.len() {
        let pat = lines[idx];
        let k: usize = if idx + 1 < lines.len() {
            std::str::from_utf8(lines[idx + 1]).unwrap().trim().parse().unwrap_or(0)
        } else {
            0
        };
        let subs_start = idx + 2;
        let subs_end = (subs_start + k).min(lines.len());
        idx = subs_start + k;
        let mut p = P { s: pat, i: 0 };
        let res = p.regex();
        let node = match res {
            Ok(n) if p.i == pat.len() => n,
            _ => {
                out.extend_from_slice(b"INVALID\n");
                continue;
            }
        };
        if k == 0 {
            continue;
        }
        let mut b = B { follow: Vec::new(), masks: Vec::new() };
        let fr = b.build(&node);
        let npos = b.masks.len();
        let nw = ((npos + 63) / 64).max(1).min(W);
        let mut cm: Vec<BS> = vec![[0; W]; 128];
        for (pp, &m) in b.masks.iter().enumerate() {
            for c in 0..128 {
                if (m >> c) & 1 == 1 {
                    cm[c][pp / 64] |= 1u64 << (pp % 64);
                }
            }
        }
        for si in subs_start..subs_end {
            let s = lines[si];
            let ok = if s.is_empty() {
                fr.nullable
            } else {
                let mut cur: BS = [0; W];
                let mut alive = true;
                for (j, &c) in s.iter().enumerate() {
                    let c = (c as usize) & 127;
                    let mut nxt: BS = [0; W];
                    if j == 0 {
                        nxt = fr.first;
                    } else {
                        for w in 0..nw {
                            let mut x = cur[w];
                            while x != 0 {
                                let t = x.trailing_zeros() as usize;
                                x &= x - 1;
                                let f = &b.follow[w * 64 + t];
                                for q in 0..nw {
                                    nxt[q] |= f[q];
                                }
                            }
                        }
                    }
                    let mut any = 0u64;
                    for q in 0..nw {
                        nxt[q] &= cm[c][q];
                        any |= nxt[q];
                    }
                    cur = nxt;
                    if any == 0 {
                        alive = false;
                        break;
                    }
                }
                alive && (0..nw).any(|q| cur[q] & fr.last[q] != 0)
            };
            out.extend_from_slice(if ok { b"YES\n" } else { b"NO\n" });
        }
    }
    io::stdout().write_all(&out).unwrap();
}

fn main() {
    let t = std::thread::Builder::new()
        .stack_size(512 * 1024 * 1024)
        .spawn(run)
        .unwrap();
    t.join().unwrap();
}
```