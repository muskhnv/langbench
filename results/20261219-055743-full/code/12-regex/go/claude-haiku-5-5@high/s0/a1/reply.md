```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
	"strings"
)

const (
	kEmpty = iota
	kSet
	kCat
	kAlt
	kRep
)

const (
	sSet = iota
	sSplit
	sMatch
)

type node struct {
	kind   int
	set    [4]uint64
	kids   []*node
	mn, mx int
}

type state struct {
	kind   int
	set    [4]uint64
	o1, o2 int
}

type invalidErr struct{}

func fail() { panic(invalidErr{}) }

func isEsc(c byte) bool { return strings.IndexByte("\\.[]()|*+?{}^-", c) >= 0 }

func addBit(s *[4]uint64, c byte) { s[c>>6] |= 1 << (c & 63) }

func single(c byte) *node {
	n := &node{kind: kSet}
	addBit(&n.set, c)
	return n
}

func nullOnly(n *node) bool {
	switch n.kind {
	case kEmpty:
		return true
	case kSet:
		return false
	case kCat, kAlt:
		for _, k := range n.kids {
			if !nullOnly(k) {
				return false
			}
		}
		return true
	case kRep:
		return n.mx == 0 || nullOnly(n.kids[0])
	}
	return false
}

type parser struct {
	p   string
	pos int
}

func (ps *parser) parseRegex() *node {
	var br []*node
	br = append(br, ps.parseBranch())
	for ps.pos < len(ps.p) && ps.p[ps.pos] == '|' {
		ps.pos++
		br = append(br, ps.parseBranch())
	}
	if len(br) == 1 {
		return br[0]
	}
	return &node{kind: kAlt, kids: br}
}

func (ps *parser) parseBranch() *node {
	var items []*node
	for ps.pos < len(ps.p) {
		c := ps.p[ps.pos]
		if c == '|' || c == ')' {
			break
		}
		items = append(items, ps.parsePiece())
	}
	switch len(items) {
	case 0:
		return &node{kind: kEmpty}
	case 1:
		return items[0]
	}
	return &node{kind: kCat, kids: items}
}

func (ps *parser) readNum() int {
	start := ps.pos
	v := 0
	for ps.pos < len(ps.p) && ps.p[ps.pos] >= '0' && ps.p[ps.pos] <= '9' {
		v = v*10 + int(ps.p[ps.pos]-'0')
		if v > 100000 {
			v = 100000
		}
		ps.pos++
	}
	if ps.pos == start {
		fail()
	}
	return v
}

func (ps *parser) parseBounds() (int, int) {
	ps.pos++ // '{'
	m := ps.readNum()
	n := 0
	if ps.pos >= len(ps.p) {
		fail()
	}
	switch ps.p[ps.pos] {
	case '}':
		ps.pos++
		n = m
	case ',':
		ps.pos++
		if ps.pos >= len(ps.p) {
			fail()
		}
		if ps.p[ps.pos] == '}' {
			ps.pos++
			n = -1
		} else {
			n = ps.readNum()
			if ps.pos >= len(ps.p) || ps.p[ps.pos] != '}' {
				fail()
			}
			ps.pos++
		}
	default:
		fail()
	}
	if m > 100 || n > 100 || (n != -1 && m > n) {
		fail()
	}
	return m, n
}

func (ps *parser) parsePiece() *node {
	a := ps.parseAtom()
	for ps.pos < len(ps.p) {
		c := ps.p[ps.pos]
		var mn, mx int
		switch c {
		case '*':
			mn, mx = 0, -1
			ps.pos++
		case '+':
			mn, mx = 1, -1
			ps.pos++
		case '?':
			mn, mx = 0, 1
			ps.pos++
		case '{':
			mn, mx = ps.parseBounds()
		default:
			return a
		}
		if nullOnly(a) || mx == 0 {
			a = &node{kind: kEmpty}
		} else {
			a = &node{kind: kRep, kids: []*node{a}, mn: mn, mx: mx}
		}
	}
	return a
}

func (ps *parser) parseAtom() *node {
	c := ps.p[ps.pos]
	switch c {
	case '(':
		ps.pos++
		sub := ps.parseRegex()
		if ps.pos >= len(ps.p) || ps.p[ps.pos] != ')' {
			fail()
		}
		ps.pos++
		return sub
	case '.':
		ps.pos++
		n := &node{kind: kSet}
		for i := range n.set {
			n.set[i] = ^uint64(0)
		}
		return n
	case '\\':
		ps.pos++
		if ps.pos >= len(ps.p) {
			fail()
		}
		c2 := ps.p[ps.pos]
		if !isEsc(c2) {
			fail()
		}
		ps.pos++
		return single(c2)
	case '[':
		return ps.parseClass()
	case '*', '+', '?', '{', '}', ']', ')':
		fail()
	}
	ps.pos++
	return single(c)
}

func (ps *parser) parseClass() *node {
	n := len(ps.p)
	ps.pos++ // '['
	neg := false
	if ps.pos < n && ps.p[ps.pos] == '^' {
		neg = true
		ps.pos++
	}
	var s [4]uint64
	count := 0
	for {
		if ps.pos >= n {
			fail()
		}
		c := ps.p[ps.pos]
		if c == ']' {
			if count == 0 {
				fail()
			}
			ps.pos++
			break
		}
		var x byte
		if c == '\\' {
			if ps.pos+1 >= n {
				fail()
			}
			x = ps.p[ps.pos+1]
			if !isEsc(x) {
				fail()
			}
			ps.pos += 2
		} else {
			x = c
			ps.pos++
		}
		if ps.pos+1 < n && ps.p[ps.pos] == '-' && ps.p[ps.pos+1] != ']' {
			ps.pos++
			var y byte
			if ps.p[ps.pos] == '\\' {
				if ps.pos+1 >= n {
					fail()
				}
				y = ps.p[ps.pos+1]
				if !isEsc(y) {
					fail()
				}
				ps.pos += 2
			} else {
				y = ps.p[ps.pos]
				ps.pos++
			}
			if x > y {
				fail()
			}
			for ch := int(x); ch <= int(y); ch++ {
				addBit(&s, byte(ch))
			}
		} else {
			addBit(&s, x)
		}
		count++
	}
	if neg {
		for i := range s {
			s[i] = ^s[i]
		}
	}
	return &node{kind: kSet, set: s}
}

type nfa struct {
	st []state
}

func (g *nfa) add(s state) int {
	g.st = append(g.st, s)
	return len(g.st) - 1
}

func (g *nfa) comp(n *node, next int) int {
	switch n.kind {
	case kEmpty:
		return next
	case kSet:
		return g.add(state{kind: sSet, set: n.set, o1: next})
	case kCat:
		cur := next
		for i := len(n.kids) - 1; i >= 0; i-- {
			cur = g.comp(n.kids[i], cur)
		}
		return cur
	case kAlt:
		last := len(n.kids) - 1
		cur := g.comp(n.kids[last], next)
		for i := last - 1; i >= 0; i-- {
			st := g.comp(n.kids[i], next)
			cur = g.add(state{kind: sSplit, o1: st, o2: cur})
		}
		return cur
	case kRep:
		child := n.kids[0]
		start := next
		if n.mx == -1 {
			s := g.add(state{kind: sSplit, o2: next})
			body := g.comp(child, s)
			g.st[s].o1 = body
			start = s
		} else {
			for i := 0; i < n.mx-n.mn; i++ {
				body := g.comp(child, start)
				start = g.add(state{kind: sSplit, o1: body, o2: next})
			}
		}
		for i := 0; i < n.mn; i++ {
			start = g.comp(child, start)
		}
		return start
	}
	return next
}

type matcher struct {
	st    []state
	start int
	mark  []int64
	gen   int64
	cur   []int
	nxt   []int
	stack []int
}

func (m *matcher) closure(s int, list *[]int) {
	stack := m.stack[:0]
	stack = append(stack, s)
	for len(stack) > 0 {
		t := stack[len(stack)-1]
		stack = stack[:len(stack)-1]
		if m.mark[t] == m.gen {
			continue
		}
		m.mark[t] = m.gen
		st := &m.st[t]
		if st.kind == sSplit {
			stack = append(stack, st.o2, st.o1)
		} else {
			*list = append(*list, t)
		}
	}
	m.stack = stack
}

func (m *matcher) run(s string) bool {
	m.gen++
	m.cur = m.cur[:0]
	m.closure(m.start, &m.cur)
	for i := 0; i < len(s); i++ {
		if len(m.cur) == 0 {
			return false
		}
		c := s[i]
		m.gen++
		m.nxt = m.nxt[:0]
		for _, t := range m.cur {
			st := &m.st[t]
			if st.kind == sSet && (st.set[c>>6]>>(c&63))&1 == 1 {
				m.closure(st.o1, &m.nxt)
			}
		}
		m.cur, m.nxt = m.nxt, m.cur
	}
	for _, t := range m.cur {
		if m.st[t].kind == sMatch {
			return true
		}
	}
	return false
}

func build(pat string) (m *matcher, ok bool) {
	defer func() {
		if r := recover(); r != nil {
			if _, isInv := r.(invalidErr); isInv {
				m = nil
				ok = false
				return
			}
			panic(r)
		}
	}()
	ps := &parser{p: pat}
	root := ps.parseRegex()
	if ps.pos != len(pat) {
		fail()
	}
	g := &nfa{}
	match := g.add(state{kind: sMatch})
	start := g.comp(root, match)
	m = &matcher{st: g.st, start: start, mark: make([]int64, len(g.st))}
	return m, true
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	lines := strings.Split(string(data), "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}
	w := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer w.Flush()
	idx := 0
	for idx < len(lines) {
		pat := lines[idx]
		idx++
		k := 0
		if idx < len(lines) {
			k, _ = strconv.Atoi(strings.TrimSpace(lines[idx]))
			idx++
		}
		m, ok := build(pat)
		if !ok {
			w.WriteString("INVALID\n")
			idx += k
			continue
		}
		for j := 0; j < k; j++ {
			s := ""
			if idx < len(lines) {
				s = lines[idx]
			}
			idx++
			if m.run(s) {
				w.WriteString("YES\n")
			} else {
				w.WriteString("NO\n")
			}
		}
	}
}
```