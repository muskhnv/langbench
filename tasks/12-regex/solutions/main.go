// Whole-string regex matcher: recursive-descent parser -> syntax tree -> Thompson NFA
// (bounded repetition expanded into copies) -> Pike-style simulation that tracks the set
// of live character states. O(states * length) per subject, no backtracking.
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
	"strings"
)

// charSet is a bitmask over the 128 ASCII codes.
type charSet [2]uint64

func (s *charSet) add(c byte)      { s[c>>6] |= 1 << (c & 63) }
func (s *charSet) has(c byte) bool { return s[c>>6]>>(c&63)&1 != 0 }

// printable is every character a subject can contain (codes 32..126).
func printable() charSet {
	var s charSet
	for c := byte(32); c < 127; c++ {
		s.add(c)
	}
	return s
}

const (
	maxCount  = 100
	unbounded = -1
	escapable = `\.[]()|*+?{}^-`
)

type nodeKind int

const (
	nSet nodeKind = iota
	nCat
	nAlt
	nRep
)

type node struct {
	kind   nodeKind
	set    charSet // nSet
	kids   []*node // nCat, nAlt; nRep has its operand in kids[0]
	lo, hi int     // nRep; hi == unbounded for no upper limit
}

// hasChar reports whether the node contains a character set; a node without one can
// only match the empty string, so repeating it is pointless.
func (n *node) hasChar() bool {
	if n.kind == nSet {
		return true
	}
	for _, k := range n.kids {
		if k.hasChar() {
			return true
		}
	}
	return false
}

// errInvalid is raised with panic inside the parser and recovered by parse.
type errInvalid struct{}

type parser struct {
	p string
	i int
}

func (p *parser) fail() { panic(errInvalid{}) }

func (p *parser) peek() (byte, bool) {
	if p.i < len(p.p) {
		return p.p[p.i], true
	}
	return 0, false
}

// parse returns the syntax tree, or nil if the pattern is invalid.
func parse(pattern string) (tree *node) {
	defer func() {
		if r := recover(); r != nil {
			if _, ok := r.(errInvalid); !ok {
				panic(r)
			}
			tree = nil
		}
	}()
	p := &parser{p: pattern}
	tree = p.alt()
	if p.i != len(p.p) { // only an unmatched ')' stops alt early
		p.fail()
	}
	return tree
}

func (p *parser) alt() *node {
	n := &node{kind: nAlt, kids: []*node{p.branch()}}
	for c, ok := p.peek(); ok && c == '|'; c, ok = p.peek() {
		p.i++
		n.kids = append(n.kids, p.branch())
	}
	return n
}

func (p *parser) branch() *node {
	n := &node{kind: nCat}
	for c, ok := p.peek(); ok && c != '|' && c != ')'; c, ok = p.peek() {
		n.kids = append(n.kids, p.piece())
	}
	return n
}

func (p *parser) piece() *node {
	n := p.atom()
	for c, ok := p.peek(); ok && strings.IndexByte("*+?{", c) >= 0; c, ok = p.peek() {
		p.i++
		lo, hi := 0, unbounded
		switch c {
		case '+':
			lo = 1
		case '?':
			hi = 1
		case '{':
			lo, hi = p.bounds()
		}
		if hi == 0 || !n.hasChar() {
			n = &node{kind: nCat} // matches only the empty string
		} else {
			n = &node{kind: nRep, kids: []*node{n}, lo: lo, hi: hi}
		}
	}
	return n
}

// bounds parses the rest of "{m}", "{m,}" or "{m,n}" after the '{'.
func (p *parser) bounds() (lo, hi int) {
	lo = p.number()
	hi = lo
	if c, ok := p.peek(); ok && c == ',' {
		p.i++
		if c, ok := p.peek(); ok && c == '}' {
			hi = unbounded
		} else {
			hi = p.number()
		}
	}
	if c, ok := p.peek(); !ok || c != '}' {
		p.fail()
	}
	p.i++
	if hi != unbounded && lo > hi {
		p.fail()
	}
	return lo, hi
}

func (p *parser) number() int {
	start, v := p.i, 0
	for c, ok := p.peek(); ok && c >= '0' && c <= '9'; c, ok = p.peek() {
		v = min(v*10+int(c-'0'), maxCount+1) // clamp so huge numbers cannot overflow
		p.i++
	}
	if p.i == start || v > maxCount {
		p.fail()
	}
	return v
}

func (p *parser) atom() *node {
	c, _ := p.peek() // branch only calls piece when a character is left
	if strings.IndexByte("*+?{}]", c) >= 0 {
		p.fail() // nothing to repeat, or a stray closer
	}
	p.i++
	switch c {
	case '(':
		n := p.alt()
		if c, ok := p.peek(); !ok || c != ')' {
			p.fail()
		}
		p.i++
		return n
	case '.':
		return &node{kind: nSet, set: printable()}
	case '[':
		return p.class()
	case '\\':
		c = p.escape()
	}
	n := &node{kind: nSet}
	n.set.add(c)
	return n
}

// escape reads the character after a backslash.
func (p *parser) escape() byte {
	c, ok := p.peek()
	if !ok || strings.IndexByte(escapable, c) < 0 {
		p.fail()
	}
	p.i++
	return c
}

func (p *parser) classChar() byte {
	c := p.p[p.i]
	p.i++
	if c == '\\' {
		return p.escape()
	}
	return c
}

func (p *parser) class() *node {
	n := &node{kind: nSet}
	negated := false
	if c, ok := p.peek(); ok && c == '^' {
		negated = true
		p.i++
	}
	items := 0
	for {
		c, ok := p.peek()
		if !ok {
			p.fail() // unterminated class
		}
		if c == ']' {
			p.i++
			break
		}
		lo, hi := p.classChar(), byte(0)
		if p.i+1 < len(p.p) && p.p[p.i] == '-' && p.p[p.i+1] != ']' {
			p.i++
			hi = p.classChar()
			if lo > hi {
				p.fail()
			}
		} else {
			hi = lo
		}
		for x := lo; x <= hi; x++ {
			n.set.add(x)
		}
		items++
	}
	if items == 0 {
		p.fail()
	}
	if negated {
		all := printable()
		n.set = charSet{all[0] &^ n.set[0], all[1] &^ n.set[1]}
	}
	return n
}

// ---- NFA ----

type stateKind int

const (
	sMatch stateKind = iota
	sChar
	sSplit
)

type state struct {
	kind      stateKind
	set       charSet // sChar: consume one character of the set, then go to out
	out, out2 int     // sSplit: go to both without consuming
}

type nfa struct {
	states []state
	start  int
}

const matchState = 0

func compile(tree *node) *nfa {
	a := &nfa{states: []state{{kind: sMatch}}}
	a.start = a.comp(tree, matchState)
	return a
}

func (a *nfa) add(s state) int {
	a.states = append(a.states, s)
	return len(a.states) - 1
}

// comp builds the states for n, continuing at next, and returns n's entry state.
func (a *nfa) comp(n *node, next int) int {
	switch n.kind {
	case nSet:
		return a.add(state{kind: sChar, set: n.set, out: next})
	case nCat:
		for i := len(n.kids) - 1; i >= 0; i-- {
			next = a.comp(n.kids[i], next)
		}
		return next
	case nAlt:
		s := a.comp(n.kids[len(n.kids)-1], next)
		for i := len(n.kids) - 2; i >= 0; i-- {
			s = a.add(state{kind: sSplit, out: a.comp(n.kids[i], next), out2: s})
		}
		return s
	}
	sub, s := n.kids[0], next
	if n.hi == unbounded {
		loop := a.add(state{kind: sSplit, out2: next})
		a.states[loop].out = a.comp(sub, loop)
		s = loop
	} else {
		for range n.hi - n.lo { // n-m optional copies X? X? ... X?
			s = a.add(state{kind: sSplit, out: a.comp(sub, s), out2: s})
		}
	}
	for range n.lo {
		s = a.comp(sub, s)
	}
	return s
}

// matcher simulates the NFA, keeping the live character states for each position.
type matcher struct {
	*nfa
	mark      []int // mark[s] == gen: s was already reached at the current position
	gen       int
	cur, next []int
	stack     []int
}

func newMatcher(a *nfa) *matcher {
	return &matcher{nfa: a, mark: make([]int, len(a.states))}
}

// closure adds every character or match state reachable from s without consuming input.
func (m *matcher) closure(s int, list []int) []int {
	m.stack = append(m.stack[:0], s)
	for len(m.stack) > 0 {
		s := m.stack[len(m.stack)-1]
		m.stack = m.stack[:len(m.stack)-1]
		if m.mark[s] == m.gen {
			continue
		}
		m.mark[s] = m.gen
		if st := &m.states[s]; st.kind == sSplit {
			m.stack = append(m.stack, st.out2, st.out)
		} else {
			list = append(list, s)
		}
	}
	return list
}

func (m *matcher) match(subject string) bool {
	m.gen++
	m.cur = m.closure(m.start, m.cur[:0])
	for i := 0; i < len(subject) && len(m.cur) > 0; i++ {
		c := subject[i]
		m.gen++
		m.next = m.next[:0]
		for _, s := range m.cur {
			if st := &m.states[s]; st.kind == sChar && st.set.has(c) {
				m.next = m.closure(st.out, m.next)
			}
		}
		m.cur, m.next = m.next, m.cur
	}
	for _, s := range m.cur {
		if s == matchState {
			return true
		}
	}
	return false
}

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	lines := strings.Split(string(data), "\n")
	lines = lines[:len(lines)-1] // every line ends with '\n'

	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()

	for i := 0; i < len(lines); {
		tree := parse(lines[i])
		k, _ := strconv.Atoi(lines[i+1])
		subjects := lines[i+2 : i+2+k]
		i += 2 + k
		if tree == nil {
			out.WriteString("INVALID\n")
			continue
		}
		m := newMatcher(compile(tree))
		for _, s := range subjects {
			if m.match(s) {
				out.WriteString("YES\n")
			} else {
				out.WriteString("NO\n")
			}
		}
	}
}
