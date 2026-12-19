## Approach

1. **Parsing and validation.** A recursive-descent parser builds an AST (`Set`, `Empty`, `Cat`, `Alt`, `Rep`) and rejects anything the grammar disallows. Characters are represented as 128-bit masks, so a literal, escape, dot, or class is a single mask, and a negated class is the complement over codes 0..127.

2. **Compilation.** The AST becomes a Thompson-style program of `Char(mask)`, `Split`, `Jmp`, and `Match` instructions. Counted repetition is expanded by emitting the body repeatedly: `X{m}` is m copies, `X{m,}` is m copies followed by a star, and `X{m,n}` is m copies followed by n−m optional copies that all skip to the same end. Stacked quantifiers simply wrap the previous node.

3. **Matching.** A Pike-style NFA simulation runs over each subject. Each step follows epsilon edges with a generation-stamped visited array, which prevents infinite loops on patterns like `(a*)*`. The subject matches only if a `Match` state is active after the last character. The simulation stops early once the active set is empty.

4. **Input handling.** Lines are read with the trailing newline (and any `\r`) stripped. An invalid pattern prints `INVALID` and skips its `k` subject lines. An empty subject or pattern is handled naturally.

I have not compiled or run this; I checked the parser and the example groups by hand.

```rust
use std::io::{self, Read, Write};

#[derive(Clone)]
enum Node {
    Set(u128),
    Empty,
    Cat(Vec<Node>),
    Alt(Vec<Node>),
    Rep(Box<Node>, usize, Option<usize>),
}

#[derive(Clone, Copy)]
enum Inst {
    Char(u128),
    Split(usize, usize),
    Jmp(usize),
    Match,
}

const ESC: &[u8] = b"\\.[]()|*+?{}^-";

fn bit(c: u8) -> u128 {
    if c < 128 { 1u128 << c } else { 0 }
}

struct Parser<'a> {
    s: &'a [u8],
    p: usize,
}

impl<'a> Parser<'a> {
    fn peek(&self) -> Option<u8> {
        self.s.get(self.p).copied()
    }

    fn parse_full(&mut self) -> Result<Node, ()> {
        let r = self.parse_regex()?;
        if self.p != self.s.len() {
            return Err(());
        }
        Ok(r)
    }

    fn parse_regex(&mut self) -> Result<Node, ()> {
        let mut br = vec![self.parse_branch()?];
        while self.peek() == Some(b'|') {
            self.p += 1;
            br.push(self.parse_branch()?);
        }
        if br.len() == 1 {
            Ok(br.pop().unwrap())
        } else {
            Ok(Node::Alt(br))
        }
    }

    fn parse_branch(&mut self) -> Result<Node, ()> {
        let mut items: Vec<Node> = Vec::new();
        loop {
            match self.peek() {
                None | Some(b'|') | Some(b')') => break,
                _ => {}
            }
            let mut node = self.parse_atom()?;
            loop {
                let (mn, mx) = match self.peek() {
                    Some(b'*') => {
                        self.p += 1;
                        (0, None)
                    }
                    Some(b'+') => {
                        self.p += 1;
                        (1, None)
                    }
                    Some(b'?') => {
                        self.p += 1;
                        (0, Some(1))
                    }
                    Some(b'{') => {
                        self.p += 1;
                        self.parse_bounds()?
                    }
                    _ => break,
                };
                node = Node::Rep(Box::new(node), mn, mx);
            }
            items.push(node);
        }
        Ok(match items.len() {
            0 => Node::Empty,
            1 => items.pop().unwrap(),
            _ => Node::Cat(items),
        })
    }

    fn parse_num(&mut self) -> Result<usize, ()> {
        let start = self.p;
        let mut v: usize = 0;
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() {
                v = (v * 10 + (c - b'0') as usize).min(100000);
                self.p += 1;
            } else {
                break;
            }
        }
        if self.p == start {
            Err(())
        } else {
            Ok(v)
        }
    }

    fn parse_bounds(&mut self) -> Result<(usize, Option<usize>), ()> {
        let m = self.parse_num()?;
        let (lo, hi) = match self.peek() {
            Some(b'}') => {
                self.p += 1;
                (m, Some(m))
            }
            Some(b',') => {
                self.p += 1;
                if self.peek() == Some(b'}') {
                    self.p += 1;
                    (m, None)
                } else {
                    let n = self.parse_num()?;
                    if self.peek() != Some(b'}') {
                        return Err(());
                    }
                    self.p += 1;
                    (m, Some(n))
                }
            }
            _ => return Err(()),
        };
        if lo > 100 {
            return Err(());
        }
        if let Some(h) = hi {
            if h > 100 || h < lo {
                return Err(());
            }
        }
        Ok((lo, hi))
    }

    fn class_char(&mut self) -> Result<u8, ()> {
        match self.peek() {
            None => Err(()),
            Some(b'\\') => {
                self.p += 1;
                match self.peek() {
                    Some(e) if ESC.contains(&e) => {
                        self.p += 1;
                        Ok(e)
                    }
                    _ => Err(()),
                }
            }
            Some(c) => {
                self.p += 1;
                Ok(c)
            }
        }
    }

    fn parse_class(&mut self) -> Result<Node, ()> {
        let mut neg = false;
        if self.peek() == Some(b'^') {
            neg = true;
            self.p += 1;
        }
        let mut mask: u128 = 0;
        let mut count = 0usize;
        loop {
            match self.peek() {
                None => return Err(()),
                Some(b']') => {
                    if count == 0 {
                        return Err(());
                    }
                    self.p += 1;
                    break;
                }
                _ => {}
            }
            let x = self.class_char()?;
            if self.peek() == Some(b'-') && self.s.get(self.p + 1) != Some(&b']') {
                self.p += 1; // skip '-'
                let y = self.class_char()?;
                if x > y {
                    return Err(());
                }
                for b in x..=y {
                    mask |= bit(b);
                }
            } else {
                mask |= bit(x);
            }
            count += 1;
        }
        if neg {
            mask = !mask;
        }
        Ok(Node::Set(mask))
    }

    fn parse_atom(&mut self) -> Result<Node, ()> {
        let c = self.peek().ok_or(())?;
        match c {
            b'(' => {
                self.p += 1;
                let r = self.parse_regex()?;
                if self.peek() != Some(b')') {
                    return Err(());
                }
                self.p += 1;
                Ok(r)
            }
            b'.' => {
                self.p += 1;
                Ok(Node::Set(u128::MAX))
            }
            b'[' => {
                self.p += 1;
                self.parse_class()
            }
            b'\\' => {
                self.p += 1;
                match self.peek() {
                    Some(e) if ESC.contains(&e) => {
                        self.p += 1;
                        Ok(Node::Set(bit(e)))
                    }
                    _ => Err(()),
                }
            }
            b'*' | b'+' | b'?' | b'{' | b'}' | b']' | b')' | b'|' => Err(()),
            _ => {
                self.p += 1;
                Ok(Node::Set(bit(c)))
            }
        }
    }
}

struct Compiler {
    insts: Vec<Inst>,
}

impl Compiler {
    fn push(&mut self, i: Inst) -> usize {
        self.insts.push(i);
        self.insts.len() - 1
    }

    fn emit(&mut self, n: &Node) {
        match n {
            Node::Set(m) => {
                self.push(Inst::Char(*m));
            }
            Node::Empty => {}
            Node::Cat(v) => {
                for x in v {
                    self.emit(x);
                }
            }
            Node::Alt(v) => {
                let mut jumps = Vec::new();
                let last = v.len() - 1;
                for (i, b) in v.iter().enumerate() {
                    if i < last {
                        let sp = self.push(Inst::Split(0, 0));
                        self.emit(b);
                        let jp = self.push(Inst::Jmp(0));
                        jumps.push(jp);
                        let next = self.insts.len();
                        self.insts[sp] = Inst::Split(sp + 1, next);
                    } else {
                        self.emit(b);
                    }
                }
                let end = self.insts.len();
                for j in jumps {
                    self.insts[j] = Inst::Jmp(end);
                }
            }
            Node::Rep(x, mn, mx) => {
                for _ in 0..*mn {
                    self.emit(x);
                }
                match mx {
                    None => {
                        let l = self.push(Inst::Split(0, 0));
                        let body = self.insts.len();
                        self.emit(x);
                        self.push(Inst::Jmp(l));
                        let out = self.insts.len();
                        self.insts[l] = Inst::Split(body, out);
                    }
                    Some(mxv) => {
                        let extra = mxv - mn;
                        let mut sps = Vec::new();
                        for _ in 0..extra {
                            let sp = self.push(Inst::Split(0, 0));
                            sps.push(sp);
                            self.emit(x);
                        }
                        let end = self.insts.len();
                        for sp in sps {
                            self.insts[sp] = Inst::Split(sp + 1, end);
                        }
                    }
                }
            }
        }
    }
}

fn add(
    insts: &[Inst],
    mark: &mut [u64],
    gen: u64,
    list: &mut Vec<usize>,
    stack: &mut Vec<usize>,
    pc: usize,
) {
    stack.push(pc);
    while let Some(p) = stack.pop() {
        if mark[p] == gen {
            continue;
        }
        mark[p] = gen;
        match insts[p] {
            Inst::Char(_) | Inst::Match => list.push(p),
            Inst::Split(a, b) => {
                stack.push(b);
                stack.push(a);
            }
            Inst::Jmp(a) => stack.push(a),
        }
    }
}

struct Sim {
    mark: Vec<u64>,
    gen: u64,
    clist: Vec<usize>,
    nlist: Vec<usize>,
    stack: Vec<usize>,
}

fn run(insts: &[Inst], sim: &mut Sim, subj: &[u8]) -> bool {
    sim.clist.clear();
    sim.gen += 1;
    add(insts, &mut sim.mark, sim.gen, &mut sim.clist, &mut sim.stack, 0);
    for &c in subj {
        if sim.clist.is_empty() {
            return false;
        }
        sim.nlist.clear();
        sim.gen += 1;
        let g = sim.gen;
        for i in 0..sim.clist.len() {
            let p = sim.clist[i];
            if let Inst::Char(m) = insts[p] {
                if (bit(c) & m) != 0 {
                    add(insts, &mut sim.mark, g, &mut sim.nlist, &mut sim.stack, p + 1);
                }
            }
        }
        std::mem::swap(&mut sim.clist, &mut sim.nlist);
    }
    sim.clist.iter().any(|&p| matches!(insts[p], Inst::Match))
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let text = input.strip_suffix('\n').unwrap_or(&input);
    let lines: Vec<&str> = text
        .split('\n')
        .map(|l| l.strip_suffix('\r').unwrap_or(l))
        .collect();

    let mut out = String::new();
    let mut idx = 0usize;
    while idx < lines.len() {
        let pat = lines[idx];
        let k: usize = lines
            .get(idx + 1)
            .and_then(|s| s.trim().parse().ok())
            .unwrap_or(0);
        idx += 2;

        let mut parser = Parser {
            s: pat.as_bytes(),
            p: 0,
        };
        match parser.parse_full() {
            Err(()) => {
                out.push_str("INVALID\n");
                idx += k;
            }
            Ok(node) => {
                let mut comp = Compiler { insts: Vec::new() };
                comp.emit(&node);
                comp.push(Inst::Match);
                let n = comp.insts.len();
                let mut sim = Sim {
                    mark: vec![0u64; n],
                    gen: 0,
                    clist: Vec::new(),
                    nlist: Vec::new(),
                    stack: Vec::new(),
                };
                for j in 0..k {
                    let subj = lines.get(idx + j).copied().unwrap_or("");
                    if run(&comp.insts, &mut sim, subj.as_bytes()) {
                        out.push_str("YES\n");
                    } else {
                        out.push_str("NO\n");
                    }
                }
                idx += k;
            }
        }
    }

    let stdout = io::stdout();
    let mut h = stdout.lock();
    h.write_all(out.as_bytes()).unwrap();
    h.flush().unwrap();
}
```