The solution validates each pattern with a recursive-descent parser and turns valid ones into a position (Glushkov) automaton. Subjects are then matched with bitsets, so patterns like `(a*)*b` cannot cause backtracking blow-ups.

**Parsing and validation.** The parser follows the grammar exactly. Any of the listed errors marks the pattern `INVALID`:
- unbalanced parentheses;
- a quantifier with nothing to repeat;
- a `}` or `]` outside a class that does not close anything;
- a bad or trailing escape;
- a malformed bound: bad syntax, a value over 100, or `m > n`;
- an empty, unterminated or reversed-range class.

Classes become a 128-bit character mask, and a leading `^` complements it.

**Expansion.** Each literal, escape, dot or class is one position. Counted repeats are instantiated with fresh positions:
- `X{m,n}` becomes m copies of X followed by n−m optional copies.
- `X{m,}` becomes m copies of X followed by a starred copy.

A subexpression with no positions can only match the empty string, so repeating it is short-circuited. This avoids blow-ups such as `(){100}`.

**Follow sets without redundant work.** "Last" sets are kept as a tree of union nodes. Each concatenation `A·B` and each star adds `first(B)` (or `first(X)`) as a pending set on the node for `last(A)` (or `last(X)`), costing one bitset OR. At the end, pending sets are pushed from parents down to leaves once. Each leaf then holds its position's follow set.

An extra "accept" bit added to the root's last node marks the final positions.

**Matching.** The active state set is a bitset over positions.
- On the first character, the active set is `first ∧ charMask[c]`.
- For each later character, it becomes the OR of the follow sets of the active positions, ANDed with the mask of positions that accept that character.
- The subject is accepted if any active position is final at the end. An empty subject is accepted exactly when the pattern is nullable.

The cost per character is about size × size/64 word operations. Under the stated limit this totals about 31M operations.

**Skipping k = 0.** When a group has no subjects, only validation is done and no automaton is built.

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
	LIT = iota
	CAT
	ALT
	REP
)

type node struct {
	kind     int
	mask     [2]uint64
	kids     []*node
	min, max int
	size     int
}

type parser struct {
	s   string
	i   int
	err bool
}

func escapable(c byte) bool {
	return strings.IndexByte("\\.[]()|*+?{}^-", c) >= 0
}

func (p *parser) parseRegex() *node {
	alts := []*node{p.parseBranch()}
	for !p.err && p.i < len(p.s) && p.s[p.i] == '|' {
		p.i++
		alts = append(alts, p.parseBranch())
	}
	if len(alts) == 1 {
		return alts[0]
	}
	return &node{kind: ALT, kids: alts}
}

func (p *parser) readNum() (int, bool) {
	start := p.i
	v := 0
	for p.i < len(p.s) && p.s[p.i] >= '0' && p.s[p.i] <= '9' {
		v = v*10 + int(p.s[p.i]-'0')
		if v > 1000 {
			v = 1001
		}
		p.i++
	}
	return v, p.i > start
}

func (p *parser) parseBranch() *node {
	n := &node{kind: CAT}
	for !p.err {
		if p.i >= len(p.s) || p.s[p.i] == '|' || p.s[p.i] == ')' {
			break
		}
		a := p.parseAtom()
		if p.err {
			return n
		}
		for p.i < len(p.s) {
			c := p.s[p.i]
			if c == '*' {
				a = &node{kind: REP, kids: []*node{a}, min: 0, max: -1}
				p.i++
			} else if c == '+' {
				a = &node{kind: REP, kids: []*node{a}, min: 1, max: -1}
				p.i++
			} else if c == '?' {
				a = &node{kind: REP, kids: []*node{a}, min: 0, max: 1}
				p.i++
			} else if c == '{' {
				p.i++
				m, ok := p.readNum()
				if !ok || p.i >= len(p.s) {
					p.err = true
					return n
				}
				mx := m
				if p.s[p.i] == '}' {
					p.i++
				} else if p.s[p.i] == ',' {
					p.i++
					if p.i < len(p.s) && p.s[p.i] == '}' {
						mx = -1
						p.i++
					} else {
						v, ok2 := p.readNum()
						if !ok2 || p.i >= len(p.s) || p.s[p.i] != '}' {
							p.err = true
							return n
						}
						p.i++
						mx = v
					}
				} else {
					p.err = true
					return n
				}
				if m > 100 || mx > 100 || (mx >= 0 && m > mx) {
					p.err = true
					return n
				}
				a = &node{kind: REP, kids: []*node{a}, min: m, max: mx}
			} else {
				break
			}
		}
		n.kids = append(n.kids, a)
	}
	return n
}

func (p *parser) readCC() (byte, bool) {
	if p.s[p.i] == '\\' {
		p.i++
		if p.i >= len(p.s) || !escapable(p.s[p.i]) {
			return 0, false
		}
		c := p.s[p.i]
		p.i++
		return c, true
	}
	c := p.s[p.i]
	p.i++
	return c, true
}

func (p *parser) parseAtom() *node {
	c := p.s[p.i]
	switch c {
	case '(':
		p.i++
		r := p.parseRegex()
		if p.err {
			return nil
		}
		if p.i >= len(p.s) || p.s[p.i] != ')' {
			p.err = true
			return nil
		}
		p.i++
		return r
	case '.':
		p.i++
		return &node{kind: LIT, mask: [2]uint64{^uint64(0), ^uint64(0)}}
	case '\\':
		p.i++
		if p.i >= len(p.s) || !escapable(p.s[p.i]) {
			p.err = true
			return nil
		}
		ch := p.s[p.i]
		p.i++
		n := &node{kind: LIT}
		n.mask[ch>>6] |= 1 << (ch & 63)
		return n
	case '[':
		p.i++
		neg := false
		if p.i < len(p.s) && p.s[p.i] == '^' {
			neg = true
			p.i++
		}
		var m [2]uint64
		count := 0
		for {
			if p.i >= len(p.s) {
				p.err = true
				return nil
			}
			if p.s[p.i] == ']' {
				p.i++
				break
			}
			x, ok := p.readCC()
			if !ok {
				p.err = true
				return nil
			}
			if p.i+1 < len(p.s) && p.s[p.i] == '-' && p.s[p.i+1] != ']' {
				p.i++
				y, ok := p.readCC()
				if !ok || y < x {
					p.err = true
					return nil
				}
				for ch := int(x); ch <= int(y); ch++ {
					m[ch>>6] |= 1 << uint(ch&63)
				}
			} else {
				m[x>>6] |= 1 << (x & 63)
			}
			count++
		}
		if count == 0 {
			p.err = true
			return nil
		}
		if neg {
			m[0] = ^m[0]
			m[1] = ^m[1]
		}
		return &node{kind: LIT, mask: m}
	case ']', '}', '*', '+', '?', '{', ')':
		p.err = true
		return nil
	}
	p.i++
	n := &node{kind: LIT}
	n.mask[c>>6] |= 1 << (c & 63)
	return n
}

const CAP = 1 << 20

func computeSize(n *node) int {
	s := 0
	switch n.kind {
	case LIT:
		s = 1
	case CAT, ALT:
		for _, k := range n.kids {
			s += computeSize(k)
		}
	case REP:
		c := computeSize(n.kids[0])
		cnt := n.max
		if n.max < 0 {
			cnt = n.min + 1
		}
		s = c * cnt
	}
	if s > CAP {
		s = CAP
	}
	n.size = s
	return s
}

type frag struct {
	first []uint64
	last  int
	null  bool
}

var (
	W        int
	posMask  [][2]uint64
	nodePos  []int
	nodeKids [][]int
	nodePend [][]uint64
)

func newNode(pos int, kids []int) int {
	nodePos = append(nodePos, pos)
	nodeKids = append(nodeKids, kids)
	nodePend = append(nodePend, nil)
	return len(nodePos) - 1
}

func addPending(id int, f []uint64) {
	if nodePend[id] == nil {
		nodePend[id] = make([]uint64, W)
	}
	d := nodePend[id]
	for i := range f {
		d[i] |= f[i]
	}
}

func unionSet(x, y []uint64) []uint64 {
	if x == nil {
		return y
	}
	if y == nil {
		return x
	}
	r := make([]uint64, W)
	for i := range r {
		r[i] = x[i] | y[i]
	}
	return r
}

func unionNode(x, y int) int {
	if x < 0 {
		return y
	}
	if y < 0 {
		return x
	}
	return newNode(-1, []int{x, y})
}

func cat(a, b frag) frag {
	if a.last >= 0 && b.first != nil {
		addPending(a.last, b.first)
	}
	r := frag{first: a.first, last: b.last, null: a.null && b.null}
	if a.null {
		r.first = unionSet(a.first, b.first)
	}
	if b.null {
		r.last = unionNode(b.last, a.last)
	}
	return r
}

func build(n *node) frag {
	switch n.kind {
	case LIT:
		p := len(posMask)
		posMask = append(posMask, n.mask)
		id := newNode(p, nil)
		f := make([]uint64, W)
		f[p>>6] |= 1 << uint(p&63)
		return frag{f, id, false}
	case CAT:
		res := frag{nil, -1, true}
		for _, k := range n.kids {
			res = cat(res, build(k))
		}
		return res
	case ALT:
		res := frag{nil, -1, false}
		var lasts []int
		for _, k := range n.kids {
			f := build(k)
			res.first = unionSet(res.first, f.first)
			if f.last >= 0 {
				lasts = append(lasts, f.last)
			}
			if f.null {
				res.null = true
			}
		}
		if len(lasts) == 1 {
			res.last = lasts[0]
		} else if len(lasts) > 1 {
			res.last = newNode(-1, lasts)
		}
		return res
	case REP:
		c := n.kids[0]
		if c.size == 0 {
			return frag{nil, -1, true}
		}
		res := frag{nil, -1, true}
		for i := 0; i < n.min; i++ {
			res = cat(res, build(c))
		}
		if n.max < 0 {
			f := build(c)
			if f.last >= 0 && f.first != nil {
				addPending(f.last, f.first)
			}
			f.null = true
			res = cat(res, f)
		} else {
			for i := n.min; i < n.max; i++ {
				f := build(c)
				f.null = true
				res = cat(res, f)
			}
		}
		return res
	}
	return frag{nil, -1, true}
}

func main() {
	data, _ := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<20))
	text := string(data)
	lines := strings.Split(text, "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}
	for i := range lines {
		lines[i] = strings.TrimRight(lines[i], "\r")
	}
	out := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer out.Flush()
	idx := 0
	for idx < len(lines) {
		pat := lines[idx]
		idx++
		if idx >= len(lines) {
			break
		}
		k, _ := strconv.Atoi(strings.TrimSpace(lines[idx]))
		idx++
		subs := lines[idx:min(idx+k, len(lines))]
		idx += k
		p := &parser{s: pat}
		root := p.parseRegex()
		if !p.err && p.i < len(p.s) {
			p.err = true
		}
		if p.err {
			out.WriteString("INVALID\n")
			continue
		}
		if k == 0 {
			continue
		}
		size := computeSize(root)
		W = (size + 1 + 63) / 64
		posMask = posMask[:0]
		nodePos = nodePos[:0]
		nodeKids = nodeKids[:0]
		nodePend = nodePend[:0]
		rf := build(root)
		acc := make([]uint64, W)
		acc[size>>6] |= 1 << uint(size&63)
		if rf.last >= 0 {
			addPending(rf.last, acc)
		}
		follow := make([][]uint64, size)
		final := make([]bool, size)
		for id := len(nodePos) - 1; id >= 0; id-- {
			pd := nodePend[id]
			if nodePos[id] >= 0 {
				pp := nodePos[id]
				follow[pp] = pd
				if pd != nil && pd[size>>6]&(1<<uint(size&63)) != 0 {
					final[pp] = true
				}
			} else if pd != nil {
				for _, ch := range nodeKids[id] {
					addPending(ch, pd)
				}
			}
		}
		charMask := make([][]uint64, 128)
		for c := 0; c < 128; c++ {
			cm := make([]uint64, W)
			for pp := 0; pp < size; pp++ {
				if posMask[pp][c>>6]&(1<<uint(c&63)) != 0 {
					cm[pp>>6] |= 1 << uint(pp&63)
				}
			}
			charMask[c] = cm
		}
		S := make([]uint64, W)
		N := make([]uint64, W)
		for _, s := range subs {
			if len(s) == 0 {
				if rf.null {
					out.WriteString("YES\n")
				} else {
					out.WriteString("NO\n")
				}
				continue
			}
			if rf.first == nil {
				out.WriteString("NO\n")
				continue
			}
			alive := false
			cm := charMask[s[0]&127]
			for w := 0; w < W; w++ {
				S[w] = rf.first[w] & cm[w]
				if S[w] != 0 {
					alive = true
				}
			}
			for i := 1; i < len(s) && alive; i++ {
				for w := range N {
					N[w] = 0
				}
				for w := 0; w < W; w++ {
					x := S[w]
					for x != 0 {
						t := bits.TrailingZeros64(x)
						x &= x - 1
						f := follow[w*64+t]
						if f != nil {
							for j := range N {
								N[j] |= f[j]
							}
						}
					}
				}
				cm = charMask[s[i]&127]
				alive = false
				for w := 0; w < W; w++ {
					S[w] = N[w] & cm[w]
					if S[w] != 0 {
						alive = true
					}
				}
			}
			ok := false
			if alive {
				for w := 0; w < W && !ok; w++ {
					x := S[w]
					for x != 0 {
						t := bits.TrailingZeros64(x)
						x &= x - 1
						pp := w*64 + t
						if pp < size && final[pp] {
							ok = true
							break
						}
					}
				}
			}
			if ok {
				out.WriteString("YES\n")
			} else {
				out.WriteString("NO\n")
			}
		}
	}
}
```