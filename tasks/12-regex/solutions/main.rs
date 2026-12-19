// Whole-string regex matcher: recursive-descent parser -> syntax tree -> Thompson NFA
// (bounded repetition expanded into copies) -> Pike-style simulation that tracks the set
// of live character states. O(states * length) per subject, no backtracking.
use std::io::{self, Read, Write};

const MAX_COUNT: u32 = 100;
const ESCAPABLE: &[u8] = b"\\.[]()|*+?{}^-";

/// A set of ASCII characters as a bitmask; bit c stands for character code c.
type CharSet = u128;

/// Every character a subject can contain (codes 32..126).
const PRINTABLE: CharSet = ((1 << 127) - 1) & !((1 << 32) - 1);

fn has(set: CharSet, c: u8) -> bool {
    set >> c & 1 != 0
}

enum Node {
    Set(CharSet),
    Cat(Vec<Node>),
    Alt(Vec<Node>),
    /// Operand, minimum count, maximum count (None for no upper limit).
    Rep(Box<Node>, u32, Option<u32>),
}

impl Node {
    fn empty() -> Node {
        Node::Cat(Vec::new())
    }

    /// Whether the node contains a character set; one without can only match "".
    fn has_char(&self) -> bool {
        match self {
            Node::Set(_) => true,
            Node::Cat(kids) | Node::Alt(kids) => kids.iter().any(Node::has_char),
            Node::Rep(sub, _, _) => sub.has_char(),
        }
    }
}

struct Invalid;

struct Parser<'a> {
    p: &'a [u8],
    i: usize,
}

impl Parser<'_> {
    fn peek(&self) -> Option<u8> {
        self.p.get(self.i).copied()
    }

    fn eat(&mut self, c: u8) -> bool {
        let found = self.peek() == Some(c);
        if found {
            self.i += 1;
        }
        found
    }

    fn parse(pattern: &[u8]) -> Result<Node, Invalid> {
        let mut p = Parser { p: pattern, i: 0 };
        let tree = p.alt()?;
        // Only an unmatched ')' stops alt() early.
        if p.i == p.p.len() { Ok(tree) } else { Err(Invalid) }
    }

    fn alt(&mut self) -> Result<Node, Invalid> {
        let mut branches = vec![self.branch()?];
        while self.eat(b'|') {
            branches.push(self.branch()?);
        }
        Ok(Node::Alt(branches))
    }

    fn branch(&mut self) -> Result<Node, Invalid> {
        let mut pieces = Vec::new();
        while self.peek().is_some_and(|c| c != b'|' && c != b')') {
            pieces.push(self.piece()?);
        }
        Ok(Node::Cat(pieces))
    }

    fn piece(&mut self) -> Result<Node, Invalid> {
        let mut node = self.atom()?;
        while let Some(c @ (b'*' | b'+' | b'?' | b'{')) = self.peek() {
            self.i += 1;
            let (lo, hi) = match c {
                b'*' => (0, None),
                b'+' => (1, None),
                b'?' => (0, Some(1)),
                _ => self.bounds()?,
            };
            node = if hi == Some(0) || !node.has_char() {
                Node::empty() // matches only the empty string
            } else {
                Node::Rep(Box::new(node), lo, hi)
            };
        }
        Ok(node)
    }

    /// Parses the rest of "{m}", "{m,}" or "{m,n}" after the '{'.
    fn bounds(&mut self) -> Result<(u32, Option<u32>), Invalid> {
        let lo = self.number()?;
        let mut hi = Some(lo);
        if self.eat(b',') {
            hi = if self.peek() == Some(b'}') { None } else { Some(self.number()?) };
        }
        if !self.eat(b'}') || hi.is_some_and(|hi| lo > hi) {
            return Err(Invalid);
        }
        Ok((lo, hi))
    }

    fn number(&mut self) -> Result<u32, Invalid> {
        let start = self.i;
        let mut v = 0;
        while let Some(c @ b'0'..=b'9') = self.peek() {
            // Clamp so that arbitrarily long numbers cannot overflow.
            v = (v * 10 + u32::from(c - b'0')).min(MAX_COUNT + 1);
            self.i += 1;
        }
        if self.i == start || v > MAX_COUNT { Err(Invalid) } else { Ok(v) }
    }

    fn atom(&mut self) -> Result<Node, Invalid> {
        // branch() only calls piece() when a character is left.
        let c = self.p[self.i];
        if b"*+?{}]".contains(&c) {
            return Err(Invalid); // nothing to repeat, or a stray closer
        }
        self.i += 1;
        Ok(match c {
            b'(' => {
                let node = self.alt()?;
                if !self.eat(b')') {
                    return Err(Invalid);
                }
                node
            }
            b'.' => Node::Set(PRINTABLE),
            b'[' => self.class()?,
            b'\\' => Node::Set(1 << self.escape()?),
            _ => Node::Set(1 << c),
        })
    }

    /// Reads the character after a backslash.
    fn escape(&mut self) -> Result<u8, Invalid> {
        match self.peek() {
            Some(c) if ESCAPABLE.contains(&c) => {
                self.i += 1;
                Ok(c)
            }
            _ => Err(Invalid),
        }
    }

    fn class_char(&mut self) -> Result<u8, Invalid> {
        let c = self.p[self.i];
        self.i += 1;
        if c == b'\\' { self.escape() } else { Ok(c) }
    }

    fn class(&mut self) -> Result<Node, Invalid> {
        let negated = self.eat(b'^');
        let mut set: CharSet = 0;
        let mut items = 0;
        loop {
            match self.peek() {
                None => return Err(Invalid), // unterminated class
                Some(b']') => {
                    self.i += 1;
                    break;
                }
                Some(_) => {}
            }
            let lo = self.class_char()?;
            let mut hi = lo;
            if self.peek() == Some(b'-') && self.p.get(self.i + 1).is_some_and(|&c| c != b']') {
                self.i += 1;
                hi = self.class_char()?;
                if lo > hi {
                    return Err(Invalid);
                }
            }
            for x in lo..=hi {
                set |= 1 << x;
            }
            items += 1;
        }
        if items == 0 {
            return Err(Invalid);
        }
        Ok(Node::Set(if negated { PRINTABLE & !set } else { set }))
    }
}

// ---- NFA ----

#[derive(Clone, Copy)]
enum State {
    Match,
    /// Consume one character of the set, then continue at the target.
    Char(CharSet, usize),
    /// Continue at both targets without consuming input.
    Split(usize, usize),
}

const MATCH_STATE: usize = 0;

struct Nfa {
    states: Vec<State>,
    start: usize,
}

impl Nfa {
    fn compile(tree: &Node) -> Nfa {
        let mut nfa = Nfa { states: vec![State::Match], start: MATCH_STATE };
        nfa.start = nfa.comp(tree, MATCH_STATE);
        nfa
    }

    fn add(&mut self, s: State) -> usize {
        self.states.push(s);
        self.states.len() - 1
    }

    /// Builds the states for `node`, continuing at `next`; returns its entry state.
    fn comp(&mut self, node: &Node, next: usize) -> usize {
        match node {
            &Node::Set(set) => self.add(State::Char(set, next)),
            Node::Cat(kids) => kids.iter().rev().fold(next, |next, kid| self.comp(kid, next)),
            Node::Alt(kids) => {
                let (last, rest) = kids.split_last().expect("alternation has a branch");
                let mut s = self.comp(last, next);
                for kid in rest.iter().rev() {
                    let first = self.comp(kid, next);
                    s = self.add(State::Split(first, s));
                }
                s
            }
            &Node::Rep(ref sub, lo, hi) => {
                let mut s = next;
                match hi {
                    None => {
                        let lp = self.add(State::Split(MATCH_STATE, next)); // patched below
                        let body = self.comp(sub, lp);
                        self.states[lp] = State::Split(body, next);
                        s = lp;
                    }
                    Some(hi) => {
                        // hi - lo optional copies: X? X? ... X?
                        for _ in lo..hi {
                            let body = self.comp(sub, s);
                            s = self.add(State::Split(body, s));
                        }
                    }
                }
                for _ in 0..lo {
                    s = self.comp(sub, s);
                }
                s
            }
        }
    }
}

/// Simulates the NFA, keeping the live character states for each position.
struct Matcher<'a> {
    nfa: &'a Nfa,
    /// mark[s] == gen: s was already reached at the current position.
    mark: Vec<u64>,
    generation: u64,
    cur: Vec<usize>,
    next: Vec<usize>,
    stack: Vec<usize>,
}

impl<'a> Matcher<'a> {
    fn new(nfa: &'a Nfa) -> Self {
        Matcher {
            nfa,
            mark: vec![0; nfa.states.len()],
            generation: 0,
            cur: Vec::new(),
            next: Vec::new(),
            stack: Vec::new(),
        }
    }

    /// Adds every character or match state reachable from `s` without consuming input.
    fn closure(&mut self, s: usize, list: &mut Vec<usize>) {
        self.stack.push(s);
        while let Some(s) = self.stack.pop() {
            if self.mark[s] == self.generation {
                continue;
            }
            self.mark[s] = self.generation;
            match self.nfa.states[s] {
                State::Split(a, b) => self.stack.extend([b, a]),
                _ => list.push(s),
            }
        }
    }

    fn matches(&mut self, subject: &[u8]) -> bool {
        let mut cur = std::mem::take(&mut self.cur);
        let mut next = std::mem::take(&mut self.next);
        cur.clear();
        self.generation += 1;
        self.closure(self.nfa.start, &mut cur);
        for &c in subject {
            if cur.is_empty() {
                break;
            }
            self.generation += 1;
            next.clear();
            for &s in &cur {
                if let State::Char(set, to) = self.nfa.states[s] {
                    if has(set, c) {
                        self.closure(to, &mut next);
                    }
                }
            }
            std::mem::swap(&mut cur, &mut next);
        }
        let found = cur.contains(&MATCH_STATE);
        self.cur = cur;
        self.next = next;
        found
    }
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let body = data.strip_suffix(b"\n").unwrap_or(&data);
    let mut lines = body.split(|&b| b == b'\n');

    let mut out = io::BufWriter::new(io::stdout().lock());
    while let Some(pattern) = lines.next() {
        let Some(k_line) = lines.next() else { break }; // empty input: no groups
        let k: usize = std::str::from_utf8(k_line).unwrap().parse().unwrap();
        let subjects = lines.by_ref().take(k);
        let Ok(tree) = Parser::parse(pattern) else {
            subjects.for_each(drop);
            out.write_all(b"INVALID\n").unwrap();
            continue;
        };
        let nfa = Nfa::compile(&tree);
        let mut matcher = Matcher::new(&nfa);
        for subject in subjects {
            let answer: &[u8] = if matcher.matches(subject) { b"YES\n" } else { b"NO\n" };
            out.write_all(answer).unwrap();
        }
    }
    out.flush().unwrap();
}
