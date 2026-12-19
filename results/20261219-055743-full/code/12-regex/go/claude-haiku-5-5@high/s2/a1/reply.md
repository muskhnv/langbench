```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
	"strings"
)

const escChars = "\\.[]()|*+?{}^-"

type kind uint8

const (
	kLit kind = iota
	kCat
	kAlt
	kRep
	kEmpty
)

type cset [2]uint64

func (s *cset) add(c int) {
	s[c>>6] |= 1 << uint(c&63)
}

func (s *cset) has(c int) bool {
	if c < 0 || c >= 128 {
		return false
	}
	return (s[c>>6]>>uint(c&63))&1 == 1
}

type node struct {
	k        kind
	cs       cset
	kids     []*node
	min, max int
}

type invalid struct{}

type parser struct {
	p   string
	pos int
}

func (ps *parser) fail() {
	panic(invalid{})
}

func (ps *parser) regex() *node {
	first := ps.branch()
	if ps.pos >= len(ps.p) || ps.p[ps.pos] != '|' {
		return first
	}
	alts := []*node{first}
	for ps.pos < len(ps.p) && ps.p[ps.pos] == '|' {
		ps.pos++
		alts = append(alts, ps.branch())
	}
	return &node{k: kAlt, kids: alts}
}

func (ps *parser) branch() *node {
	var items []*node
	for ps.pos < len(ps.p) && ps.p[ps.pos] != '|' && ps.p[ps.pos] != ')' {
		items = append(items, ps.piece())
	}
	switch len(items) {
	case 0:
		return &node{k: kEmpty}
	case 1:
		return items[0]
	}
	return &node{k: kCat, kids: items}
}

func (ps *parser) piece() *node {
	n := ps.atom()
	for ps.pos < len(ps.p) {
		switch ps.p[ps.pos] {
		case '*':
			ps.pos++
			n = &node{k: kRep, kids: []*node{n}, min: 0, max: -1}
		case '+':
			ps.pos++
			n = &node{k: kRep, kids: []*node{n}, min: 1, max: -1}
		case '?':
			ps.pos++
			n = &node{k: kRep, kids: []*node{n}, min: 0, max: 1}
		case '{':
			ps.pos++
			m, x := ps.bounds()
			n = &node{k: kRep, kids: []*node{n}, min: m, max: x}
		default:
			return n
		}
	}
	return n
}

func (ps *parser) num() (int, bool) {
	start := ps.pos
	v := 0
	for ps.pos < len(ps.p) && ps.p[ps.pos] >= '0' && ps.p[ps.pos] <= '9' {
		v = v*10 + int(ps.p[ps.pos]-'0')
		if v > 101 {
			v = 101
		}
		ps.pos++
	}
	if ps.pos == start {
		return 0, false
	}
	return v, true
}

// bounds parses the part after '{' up to and including '}'.
func (ps *parser) bounds() (int, int) {
	m, ok := ps.num()
	if !ok {
		ps.fail()
	}
	if ps.pos < len(ps.p) && ps.p[ps.pos] == '}' {
		ps.pos++
		if m > 100 {
			ps.fail()
		}
		return m, m
	}
	if ps.pos >= len(ps.p) || ps.p[ps.pos] != ',' {
		ps.fail()
	}
	ps.pos++
	if ps.pos < len(ps.p) && ps.p[ps.pos] == '}' {
		ps.pos++
		if m > 100 {
			ps.fail()
		}
		return m, -1
	}
	n, ok2 := ps.num()
	if !ok2 {
		ps.fail()
	}
	if ps.pos >= len(ps.p) || ps.p[ps.pos] != '}' {
		ps.fail()
	}
	ps.pos++
	if m > 100 || n > 100 || m > n {
		ps.fail()
	}
	return m, n
}

func (ps *parser) atom() *node {
	c := ps.p[ps.pos]
	switch c {
	case '(':
		ps.pos++
		inner := ps.regex()
		if ps.pos >= len(ps.p) || ps.p[ps.pos] != ')' {
			ps.fail()
		}
		ps.pos++
		return inner
	case '.':
		ps.pos++
		var s cset
		for i := 0; i < 128; i++ {
			s.add(i)
		}
		return &node{k: kLit, cs: s}
	case '\\':
		if ps.pos+1 >= len(ps.p) {
			ps.fail()
		}
		ch := ps.p[ps.pos+1]
		if strings.IndexByte(escChars, ch) < 0 {
			ps.fail()
		}
		ps.pos += 2
		var s cset
		s.add(int(ch))
		return &node{k: kLit, cs: s}
	case '[':
		s := ps.class()
		return &node{k: kLit, cs: s}
	case '*', '+', '?', '{', '}', ']':
		ps.fail()
	}
	ps.pos++
	var s cset
	s.add(int(c))
	return &node{k: kLit, cs: s}
}

// classChar reads one class character (handles escapes); pos must be < len.
func (ps *parser) classChar() byte {
	if ps.pos >= len(ps.p) {
		ps.fail()
	}
	if ps.p[ps.pos] == '\\' {
		if ps.pos+1 >= len(ps.p) {
			ps.fail()
		}
		ch := ps.p[ps.pos+1]
		if strings.IndexByte(escChars, ch) < 0 {
			ps.fail()
		}
		ps.pos += 2
		return ch
	}
	ch := ps.p[ps.pos]
	ps.pos++
	return ch
}

func (ps *parser) class() cset {
	ps.pos++ // skip '['
	neg := false
	if ps.pos < len(ps.p) && ps.p[ps.pos] == '^' {
		neg = true
		ps.pos++
	}
	var s cset
	count := 0
	for {
		if ps.pos >= len(ps.p) {
			ps.fail()
		}
		if ps.p[ps.pos] == ']' {
			if count == 0 {
				ps.fail()
			}
			ps.pos++
			break
		}
		x := ps.classChar()
		if ps.pos+1 < len(ps.p) && ps.p[ps.pos] == '-' && ps.p[ps.pos+1] != ']' {
			ps.pos++
			y := ps.classChar()
			if x > y {
				ps.fail()
			}
			for c := int(x); c <= int(y); c++ {
				s.add(c)
			}
		} else {
			s.add(int(x))
		}
		count++
	}
	if neg {
		s[0] = ^s[0]
		s[1] = ^s[1]
	}
	return s
}

func parsePattern(p string) (root *node, ok bool) {
	defer func() {
		if r := recover(); r != nil {
			if _, is := r.(invalid); is {
				root = nil
				ok = false
				return
			}
			panic(r)
		}
	}()
	ps := &parser{p: p}
	root = ps.regex()
	if ps.pos != len(p) {
		panic(invalid{})
	}
	return root, true
}

const (
	tChar uint8 = iota
	tSplit
	tMatch
)

type nfa struct {
	typ []uint8
	cs  []cset
	o1  []int32
	o2  []int32
}

func (g *nfa) newNode(t uint8, cs cset, a, b int32) int32 {
	g.typ = append(g.typ, t)
	g.cs = append(g.cs, cs)
	g.o1 = append(g.o1, a)
	g.o2 = append(g.o2, b)
	return int32(len(g.typ) - 1)
}

func (g *nfa) comp(n *node, next int32) int32 {
	switch n.k {
	case kLit:
		return g.newNode(tChar, n.cs, next, -1)
	case kEmpty:
		return next
	case kCat:
		cur := next
		for i := len(n.kids) - 1; i >= 0; i-- {
			cur = g.comp(n.kids[i], cur)
		}
		return cur
	case kAlt:
		last := g.comp(n.kids[len(n.kids)-1], next)
		for i := len(n.kids) - 2; i >= 0; i-- {
			b := g.comp(n.kids[i], next)
			last = g.newNode(tSplit, cset{}, b, last)
		}
		return last
	case kRep:
		kid := n.kids[0]
		cur := next
		if n.max < 0 {
			s := g.newNode(tSplit, cset{}, -1, next)
			body := g.comp(kid, s)
			g.o1[s] = body
			cur = s
		} else {
			for i := 0; i < n.max-n.min; i++ {
				b := g.comp(kid, cur)
				cur = g.newNode(tSplit, cset{}, b, cur)
			}
		}
		for i := 0; i < n.min; i++ {
			cur = g.comp(kid, cur)
		}
		return cur
	}
	return next
}

type matcher struct {
	g       *nfa
	mark    []uint32
	gen     uint32
	out     []int32
	matched bool
	start   int32
	a, b    []int32
}

func (m *matcher) add(id int32) {
	if m.mark[id] == m.gen {
		return
	}
	m.mark[id] = m.gen
	switch m.g.typ[id] {
	case tSplit:
		m.add(m.g.o1[id])
		m.add(m.g.o2[id])
	case tChar:
		m.out = append(m.out, id)
	case tMatch:
		m.matched = true
	}
}

func (m *matcher) run(s string) bool {
	cur := m.a[:0]
	spare := m.b[:0]
	m.gen++
	m.matched = false
	m.out = cur
	m.add(m.start)
	cur = m.out
	ok := true
	for i := 0; i < len(s); i++ {
		if len(cur) == 0 {
			ok = false
			break
		}
		c := int(s[i])
		m.out = spare[:0]
		m.gen++
		m.matched = false
		for _, id := range cur {
			if m.g.cs[id].has(c) {
				m.add(m.g.o1[id])
			}
		}
		spare = cur
		cur = m.out
	}
	m.a = cur
	m.b = spare
	if !ok {
		return false
	}
	return m.matched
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
		if idx+1 >= len(lines) {
			break
		}
		pat := lines[idx]
		k, err := strconv.Atoi(strings.TrimSpace(lines[idx+1]))
		if err != nil {
			break
		}
		idx += 2
		root, ok := parsePattern(pat)
		if !ok {
			w.WriteString("INVALID\n")
			idx += k
			continue
		}
		g := &nfa{}
		match := g.newNode(tMatch, cset{}, -1, -1)
		start := g.comp(root, match)
		m := &matcher{g: g, mark: make([]uint32, len(g.typ)), start: start}
		for j := 0; j < k && idx < len(lines); j++ {
			subj := lines[idx]
			idx++
			if m.run(subj) {
				w.WriteString("YES\n")
			} else {
				w.WriteString("NO\n")
			}
		}
	}
}
```