```go
package main

import (
	"bufio"
	"io"
	"math/bits"
	"os"
	"strconv"
	"strings"
)

const (
	kLit = iota
	kCat
	kAlt
	kRep
)

type node struct {
	kind     int
	set      [2]uint64
	kids     []*node
	min, max int
	sz       int
}

func isEsc(c byte) bool { return strings.IndexByte("\\.[]()|*+?{}^-", c) >= 0 }

func litNode(c byte) *node {
	var set [2]uint64
	if c < 128 {
		set[c>>6] |= 1 << uint(c&63)
	}
	return &node{kind: kLit, set: set}
}

func mkRep(kid *node, min, max int) *node {
	return &node{kind: kRep, kids: []*node{kid}, min: min, max: max}
}

type parser struct {
	s   string
	pos int
}

func (p *parser) regex(inGroup bool) (*node, bool) {
	var br []*node
	for {
		b, ok := p.branch(inGroup)
		if !ok {
			return nil, false
		}
		br = append(br, b)
		if p.pos < len(p.s) && p.s[p.pos] == '|' {
			p.pos++
			continue
		}
		break
	}
	if len(br) == 1 {
		return br[0], true
	}
	return &node{kind: kAlt, kids: br}, true
}

func (p *parser) branch(inGroup bool) (*node, bool) {
	var items []*node
	s := p.s
	for p.pos < len(s) {
		c := s[p.pos]
		if c == '|' {
			break
		}
		if c == ')' {
			if inGroup {
				break
			}
			return nil, false
		}
		var a *node
		switch c {
		case '*', '+', '?', '{', '}', ']':
			return nil, false
		case '(':
			p.pos++
			sub, ok := p.regex(true)
			if !ok || p.pos >= len(s) || s[p.pos] != ')' {
				return nil, false
			}
			p.pos++
			a = sub
		case '.':
			p.pos++
			a = &node{kind: kLit, set: [2]uint64{^uint64(0), ^uint64(0)}}
		case '\\':
			if p.pos+1 >= len(s) || !isEsc(s[p.pos+1]) {
				return nil, false
			}
			a = litNode(s[p.pos+1])
			p.pos += 2
		case '[':
			set, ok := p.class()
			if !ok {
				return nil, false
			}
			a = &node{kind: kLit, set: set}
		default:
			a = litNode(c)
			p.pos++
		}
		for p.pos < len(s) {
			q := s[p.pos]
			if q == '*' {
				a = mkRep(a, 0, -1)
				p.pos++
			} else if q == '+' {
				a = mkRep(a, 1, -1)
				p.pos++
			} else if q == '?' {
				a = mkRep(a, 0, 1)
				p.pos++
			} else if q == '{' {
				m, n, ok := p.bounds()
				if !ok {
					return nil, false
				}
				a = mkRep(a, m, n)
			} else {
				break
			}
		}
		items = append(items, a)
	}
	if len(items) == 1 {
		return items[0], true
	}
	return &node{kind: kCat, kids: items}, true
}

func (p *parser) num() (int, bool) {
	start := p.pos
	v := 0
	for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
		v = v*10 + int(p.s[p.pos]-'0')
		if v > 1000 {
			v = 1000
		}
		p.pos++
	}
	if p.pos == start {
		return 0, false
	}
	return v, true
}

func (p *parser) bounds() (int, int, bool) {
	s := p.s
	p.pos++ // skip '{'
	m, ok := p.num()
	if !ok {
		return 0, 0, false
	}
	if p.pos < len(s) && s[p.pos] == '}' {
		p.pos++
		if m > 100 {
			return 0, 0, false
		}
		return m, m, true
	}
	if p.pos < len(s) && s[p.pos] == ',' {
		p.pos++
		if p.pos < len(s) && s[p.pos] == '}' {
			p.pos++
			if m > 100 {
				return 0, 0, false
			}
			return m, -1, true
		}
		n, ok := p.num()
		if !ok {
			return 0, 0, false
		}
		if p.pos < len(s) && s[p.pos] == '}' {
			p.pos++
		} else {
			return 0, 0, false
		}
		if m > 100 || n > 100 || m > n {
			return 0, 0, false
		}
		return m, n, true
	}
	return 0, 0, false
}

func (p *parser) classChar() (byte, bool) {
	s := p.s
	c := s[p.pos]
	if c == '\\' {
		if p.pos+1 >= len(s) || !isEsc(s[p.pos+1]) {
			return 0, false
		}
		p.pos += 2
		return s[p.pos-1], true
	}
	p.pos++
	return c, true
}

func (p *parser) class() ([2]uint64, bool) {
	s := p.s
	p.pos++ // skip '['
	neg := false
	if p.pos < len(s) && s[p.pos] == '^' {
		neg = true
		p.pos++
	}
	var set [2]uint64
	add := func(ch int) {
		if ch < 128 {
			set[ch>>6] |= 1 << uint(ch&63)
		}
	}
	cnt := 0
	for {
		if p.pos >= len(s) {
			return set, false
		}
		c := s[p.pos]
		if c == ']' {
			if cnt == 0 {
				return set, false
			}
			p.pos++
			break
		}
		x, ok := p.classChar()
		if !ok {
			return set, false
		}
		if p.pos < len(s) && s[p.pos] == '-' && !(p.pos+1 < len(s) && s[p.pos+1] == ']') {
			p.pos++
			if p.pos >= len(s) {
				return set, false
			}
			y, ok := p.classChar()
			if !ok {
				return set, false
			}
			if y < x {
				return set, false
			}
			for ch := int(x); ch <= int(y); ch++ {
				add(ch)
			}
		} else {
			add(int(x))
		}
		cnt++
	}
	if neg {
		set[0] = ^set[0]
		set[1] = ^set[1]
	}
	return set, true
}

const sizeCap = 1 << 30

func computeSize(n *node) int {
	switch n.kind {
	case kLit:
		n.sz = 1
	case kCat, kAlt:
		s := 0
		for _, k := range n.kids {
			s += computeSize(k)
			if s > sizeCap {
				s = sizeCap
			}
		}
		n.sz = s
	case kRep:
		s := computeSize(n.kids[0])
		if s == 0 {
			n.sz = 0
		} else {
			c := n.max
			if n.max == -1 {
				c = n.min + 1
			}
			v := s * c
			if v > sizeCap {
				v = sizeCap
			}
			n.sz = v
		}
	}
	return n.sz
}

type info struct {
	null        bool
	first, last []int
}

type builder struct {
	W      int
	follow [][]uint64
	preds  [][2]uint64
}

func (b *builder) setFollow(p, q int) {
	b.follow[p][q>>6] |= 1 << uint(q&63)
}

func (b *builder) seq(a, r info) info {
	for _, p := range a.last {
		for _, q := range r.first {
			b.setFollow(p, q)
		}
	}
	res := info{null: a.null && r.null}
	res.first = make([]int, 0, len(a.first)+len(r.first))
	res.first = append(res.first, a.first...)
	if a.null {
		res.first = append(res.first, r.first...)
	}
	res.last = make([]int, 0, len(a.last)+len(r.last))
	res.last = append(res.last, r.last...)
	if r.null {
		res.last = append(res.last, a.last...)
	}
	return res
}

func (b *builder) build(n *node) info {
	if n.sz == 0 {
		return info{null: true}
	}
	switch n.kind {
	case kLit:
		p := len(b.preds)
		b.preds = append(b.preds, n.set)
		return info{first: []int{p}, last: []int{p}}
	case kCat:
		res := info{null: true}
		for _, k := range n.kids {
			res = b.seq(res, b.build(k))
		}
		return res
	case kAlt:
		res := info{}
		for _, k := range n.kids {
			r := b.build(k)
			res.null = res.null || r.null
			res.first = append(res.first, r.first...)
			res.last = append(res.last, r.last...)
		}
		return res
	case kRep:
		kid := n.kids[0]
		res := info{null: true}
		for i := 0; i < n.min; i++ {
			res = b.seq(res, b.build(kid))
		}
		if n.max == -1 {
			r := b.build(kid)
			for _, p := range r.last {
				for _, q := range r.first {
					b.setFollow(p, q)
				}
			}
			r.null = true
			res = b.seq(res, r)
		} else {
			for i := n.min; i < n.max; i++ {
				r := b.build(kid)
				r.null = true
				res = b.seq(res, r)
			}
		}
		return res
	}
	return info{null: true}
}

func (b *builder) matchStr(s string, nullable bool, firstB, lastB []uint64) bool {
	if len(s) == 0 {
		return nullable
	}
	W := b.W
	cur := make([]uint64, W)
	U := make([]uint64, W)
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 128 {
			return false
		}
		if i == 0 {
			copy(U, firstB)
		} else {
			for j := range U {
				U[j] = 0
			}
			for w := 0; w < W; w++ {
				x := cur[w]
				for x != 0 {
					t := bits.TrailingZeros64(x)
					row := b.follow[w*64+t]
					for j := range U {
						U[j] |= row[j]
					}
					x &= x - 1
				}
			}
		}
		any := false
		ci := int(c)
		for w := 0; w < W; w++ {
			cur[w] = 0
			x := U[w]
			for x != 0 {
				t := bits.TrailingZeros64(x)
				q := w*64 + t
				if (b.preds[q][ci>>6]>>uint(ci&63))&1 == 1 {
					cur[w] |= 1 << uint(t)
					any = true
				}
				x &= x - 1
			}
		}
		if !any {
			return false
		}
	}
	for w := 0; w < W; w++ {
		if cur[w]&lastB[w] != 0 {
			return true
		}
	}
	return false
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	lines := strings.Split(string(data), "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}
	for i := range lines {
		lines[i] = strings.TrimSuffix(lines[i], "\r")
	}
	w := bufio.NewWriter(os.Stdout)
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
		subs := []string{}
		for j := 0; j < k && idx < len(lines); j++ {
			subs = append(subs, lines[idx])
			idx++
		}
		p := &parser{s: pat}
		root, ok := p.regex(false)
		if ok && p.pos != len(pat) {
			ok = false
		}
		if !ok {
			w.WriteString("INVALID\n")
			continue
		}
		computeSize(root)
		P := root.sz
		W := (P + 63) / 64
		b := &builder{W: W, follow: make([][]uint64, P)}
		for i := range b.follow {
			b.follow[i] = make([]uint64, W)
		}
		inf := b.build(root)
		firstB := make([]uint64, W)
		lastB := make([]uint64, W)
		for _, q := range inf.first {
			firstB[q>>6] |= 1 << uint(q&63)
		}
		for _, q := range inf.last {
			lastB[q>>6] |= 1 << uint(q&63)
		}
		for _, s := range subs {
			if b.matchStr(s, inf.null, firstB, lastB) {
				w.WriteString("YES\n")
			} else {
				w.WriteString("NO\n")
			}
		}
	}
}
```