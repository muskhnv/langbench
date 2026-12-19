The program parses each pattern with a recursive-descent parser, builds a position (Glushkov) automaton, and runs it on bitsets. There is no backtracking, so patterns like `(a*)*b` cost the same as any other pattern.

**Parsing.**
- The AST has four node kinds: a character set (literal, escape, dot or class), concatenation, alternation, and repetition `{min, max}`. `*`, `+` and `?` become `{0,∞}`, `{1,∞}` and `{0,1}`.
- Bounds are read with a cap, so a huge number like `99999999999999999999` cannot overflow. Any value over 100 is rejected.
- A pattern is invalid when:
  - the parser hits anything outside the grammar;
  - a quantifier has nothing to repeat;
  - there is a stray `)`, `}` or `]`;
  - an escape is bad or the pattern ends in `\`;
  - a class is empty, unterminated, or has a reversed range.

**Automaton.**
- Counted repetitions are expanded the way the statement describes:
  - `X{m,n}` becomes m copies of `X` followed by n−m copies of `X?`;
  - `X{m,}` becomes m copies of `X` followed by `X*`.
- The limits guarantee this expansion is small: at most 1,000 character positions and 5,000 nodes.
- For each sub-expression the builder computes three things: whether it is nullable, its first positions, and its last positions. All position sets are bitsets.
- Concatenation adds the next part's first set to the follow set of every last position of the left part. A star adds its own first set to the follow set of each of its last positions.

**Matching.**
- The candidate set starts as the root's first set.
- For each character, the matched positions are the candidates ANDed with a precomputed mask of positions that accept that character.
- The next candidate set is the union of the follow sets of the matched positions.
- A subject matches if the positions matched on its final character include a last position. An empty subject matches only if the pattern is nullable.
- Each step costs about size × size/64 word operations. Given the input bound on (size + 1) × length, that totals roughly 32 million operations.

```go
package main

import (
	"bufio"
	"io"
	"math/bits"
	"os"
	"strconv"
)

const (
	kSet = iota
	kCat
	kAlt
	kRep
)

type node struct {
	kind     int
	set      [2]uint64
	kids     []*node
	min, max int
	child    *node
}

type parser struct {
	s   string
	p   int
	err bool
}

const escapable = "\\.[]()|*+?{}^-"

func isEsc(c byte) bool {
	for i := 0; i < len(escapable); i++ {
		if escapable[i] == c {
			return true
		}
	}
	return false
}

func (ps *parser) parseRegex() *node {
	n := &node{kind: kAlt}
	n.kids = append(n.kids, ps.parseBranch())
	if ps.err {
		return nil
	}
	for ps.p < len(ps.s) && ps.s[ps.p] == '|' {
		ps.p++
		n.kids = append(n.kids, ps.parseBranch())
		if ps.err {
			return nil
		}
	}
	return n
}

func (ps *parser) parseBranch() *node {
	n := &node{kind: kCat}
	for {
		if ps.p >= len(ps.s) || ps.s[ps.p] == '|' || ps.s[ps.p] == ')' {
			break
		}
		pc := ps.parsePiece()
		if ps.err {
			return nil
		}
		n.kids = append(n.kids, pc)
	}
	return n
}

func (ps *parser) num() (int, bool) {
	st := ps.p
	v := 0
	for ps.p < len(ps.s) && ps.s[ps.p] >= '0' && ps.s[ps.p] <= '9' {
		v = v*10 + int(ps.s[ps.p]-'0')
		if v > 1000 {
			v = 1000
		}
		ps.p++
	}
	return v, ps.p > st
}

func (ps *parser) parsePiece() *node {
	a := ps.parseAtom()
	if ps.err {
		return nil
	}
	for ps.p < len(ps.s) {
		c := ps.s[ps.p]
		if c == '*' {
			ps.p++
			a = &node{kind: kRep, child: a, min: 0, max: -1}
		} else if c == '+' {
			ps.p++
			a = &node{kind: kRep, child: a, min: 1, max: -1}
		} else if c == '?' {
			ps.p++
			a = &node{kind: kRep, child: a, min: 0, max: 1}
		} else if c == '{' {
			ps.p++
			m, ok := ps.num()
			if !ok || m > 100 {
				ps.err = true
				return nil
			}
			if ps.p >= len(ps.s) {
				ps.err = true
				return nil
			}
			if ps.s[ps.p] == '}' {
				ps.p++
				a = &node{kind: kRep, child: a, min: m, max: m}
			} else if ps.s[ps.p] == ',' {
				ps.p++
				if ps.p >= len(ps.s) {
					ps.err = true
					return nil
				}
				if ps.s[ps.p] == '}' {
					ps.p++
					a = &node{kind: kRep, child: a, min: m, max: -1}
				} else {
					n, ok := ps.num()
					if !ok || n > 100 || m > n || ps.p >= len(ps.s) || ps.s[ps.p] != '}' {
						ps.err = true
						return nil
					}
					ps.p++
					a = &node{kind: kRep, child: a, min: m, max: n}
				}
			} else {
				ps.err = true
				return nil
			}
		} else {
			break
		}
	}
	return a
}

func setBit(s *[2]uint64, c int) {
	s[c>>6] |= 1 << uint(c&63)
}

func (ps *parser) classChar() (int, bool) {
	// returns char, isClose
	if ps.p >= len(ps.s) {
		ps.err = true
		return 0, false
	}
	c := ps.s[ps.p]
	if c == ']' {
		ps.p++
		return 0, true
	}
	if c == '\\' {
		if ps.p+1 >= len(ps.s) || !isEsc(ps.s[ps.p+1]) {
			ps.err = true
			return 0, false
		}
		ps.p += 2
		return int(ps.s[ps.p-1]), false
	}
	ps.p++
	return int(c), false
}

func (ps *parser) parseClass() *node {
	// '[' already consumed
	neg := false
	if ps.p < len(ps.s) && ps.s[ps.p] == '^' {
		neg = true
		ps.p++
	}
	var set [2]uint64
	cnt := 0
	for {
		x, cl := ps.classChar()
		if ps.err {
			return nil
		}
		if cl {
			break
		}
		cnt++
		if ps.p+1 < len(ps.s) && ps.s[ps.p] == '-' && ps.s[ps.p+1] != ']' {
			ps.p++
			y, cl2 := ps.classChar()
			if ps.err || cl2 {
				ps.err = true
				return nil
			}
			if x > y {
				ps.err = true
				return nil
			}
			for c := x; c <= y; c++ {
				setBit(&set, c)
			}
		} else {
			setBit(&set, x)
		}
	}
	if cnt == 0 {
		ps.err = true
		return nil
	}
	if neg {
		set[0] = ^set[0]
		set[1] = ^set[1]
	}
	return &node{kind: kSet, set: set}
}

func (ps *parser) parseAtom() *node {
	if ps.p >= len(ps.s) {
		ps.err = true
		return nil
	}
	c := ps.s[ps.p]
	switch c {
	case '(':
		ps.p++
		r := ps.parseRegex()
		if ps.err {
			return nil
		}
		if ps.p >= len(ps.s) || ps.s[ps.p] != ')' {
			ps.err = true
			return nil
		}
		ps.p++
		return r
	case '.':
		ps.p++
		return &node{kind: kSet, set: [2]uint64{^uint64(0), ^uint64(0)}}
	case '\\':
		if ps.p+1 >= len(ps.s) || !isEsc(ps.s[ps.p+1]) {
			ps.err = true
			return nil
		}
		ps.p += 2
		n := &node{kind: kSet}
		setBit(&n.set, int(ps.s[ps.p-1]))
		return n
	case '[':
		ps.p++
		return ps.parseClass()
	case '*', '+', '?', '{', '}', ']', ')', '|':
		ps.err = true
		return nil
	}
	ps.p++
	n := &node{kind: kSet}
	setBit(&n.set, int(c))
	return n
}

func count(n *node) int {
	switch n.kind {
	case kSet:
		return 1
	case kCat, kAlt:
		s := 0
		for _, k := range n.kids {
			s += count(k)
			if s > 10000000 {
				s = 10000000
			}
		}
		return s
	case kRep:
		c := count(n.child)
		t := n.min
		if n.max < 0 {
			t++
		} else {
			t = n.max
		}
		r := c * t
		if r > 10000000 {
			r = 10000000
		}
		return r
	}
	return 0
}

type res struct {
	nullable    bool
	first, last []uint64
}

type builder struct {
	W      int
	next   int
	follow []uint64
	masks  [][]uint64 // 128 x W
}

func (b *builder) empty() res {
	return res{true, make([]uint64, b.W), make([]uint64, b.W)}
}

func (b *builder) addFollow(last, first []uint64) {
	W := b.W
	for w := 0; w < W; w++ {
		x := last[w]
		for x != 0 {
			t := bits.TrailingZeros64(x)
			x &= x - 1
			p := w*64 + t
			f := b.follow[p*W : p*W+W]
			for i := 0; i < W; i++ {
				f[i] |= first[i]
			}
		}
	}
}

func (b *builder) appendSeq(acc *res, r res) {
	b.addFollow(acc.last, r.first)
	if acc.nullable {
		for i := range acc.first {
			acc.first[i] |= r.first[i]
		}
	}
	if r.nullable {
		for i := range r.last {
			r.last[i] |= acc.last[i]
		}
	}
	acc.last = r.last
	acc.nullable = acc.nullable && r.nullable
}

func (b *builder) build(n *node) res {
	switch n.kind {
	case kSet:
		p := b.next
		b.next++
		r := b.empty()
		r.nullable = false
		r.first[p>>6] |= 1 << uint(p&63)
		r.last[p>>6] |= 1 << uint(p&63)
		for c := 0; c < 128; c++ {
			if n.set[c>>6]>>(uint(c&63))&1 == 1 {
				b.masks[c][p>>6] |= 1 << uint(p&63)
			}
		}
		return r
	case kCat:
		acc := b.empty()
		for _, k := range n.kids {
			b.appendSeq(&acc, b.build(k))
		}
		return acc
	case kAlt:
		acc := b.empty()
		acc.nullable = false
		for _, k := range n.kids {
			r := b.build(k)
			acc.nullable = acc.nullable || r.nullable
			for i := range acc.first {
				acc.first[i] |= r.first[i]
				acc.last[i] |= r.last[i]
			}
		}
		return acc
	case kRep:
		acc := b.empty()
		for i := 0; i < n.min; i++ {
			b.appendSeq(&acc, b.build(n.child))
		}
		if n.max < 0 {
			r := b.build(n.child)
			b.addFollow(r.last, r.first)
			r.nullable = true
			b.appendSeq(&acc, r)
		} else {
			for i := 0; i < n.max-n.min; i++ {
				r := b.build(n.child)
				r.nullable = true
				b.appendSeq(&acc, r)
			}
		}
		return acc
	}
	return b.empty()
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	var lines []string
	st := 0
	for i := 0; i < len(data); i++ {
		if data[i] == '\n' {
			l := data[st:i]
			if len(l) > 0 && l[len(l)-1] == '\r' {
				l = l[:len(l)-1]
			}
			lines = append(lines, string(l))
			st = i + 1
		}
	}
	if st < len(data) {
		lines = append(lines, string(data[st:]))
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
		k, _ := strconv.Atoi(lines[idx])
		idx++
		subs := lines[idx:min(idx+k, len(lines))]
		idx += k
		ps := &parser{s: pat}
		root := ps.parseRegex()
		if !ps.err && ps.p != len(ps.s) {
			ps.err = true
		}
		if ps.err {
			out.WriteString("INVALID\n")
			continue
		}
		if len(subs) == 0 {
			continue
		}
		npos := count(root)
		W := (npos + 63) / 64
		if W == 0 {
			W = 1
		}
		b := &builder{W: W}
		b.follow = make([]uint64, (npos+1)*W)
		b.masks = make([][]uint64, 128)
		for c := 0; c < 128; c++ {
			b.masks[c] = make([]uint64, W)
		}
		r := b.build(root)
		cand := make([]uint64, W)
		matched := make([]uint64, W)
		for _, s := range subs {
			ok := false
			if len(s) == 0 {
				ok = r.nullable
			} else {
				copy(cand, r.first)
				for i := 0; i < len(s); i++ {
					c := int(s[i])
					if c >= 128 {
						ok = false
						break
					}
					m := b.masks[c]
					any := false
					for w := 0; w < W; w++ {
						matched[w] = cand[w] & m[w]
						if matched[w] != 0 {
							any = true
						}
					}
					if !any {
						break
					}
					if i == len(s)-1 {
						for w := 0; w < W; w++ {
							if matched[w]&r.last[w] != 0 {
								ok = true
								break
							}
						}
						break
					}
					for w := 0; w < W; w++ {
						cand[w] = 0
					}
					for w := 0; w < W; w++ {
						x := matched[w]
						for x != 0 {
							t := bits.TrailingZeros64(x)
							x &= x - 1
							p := w*64 + t
							f := b.follow[p*W : p*W+W]
							for j := 0; j < W; j++ {
								cand[j] |= f[j]
							}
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