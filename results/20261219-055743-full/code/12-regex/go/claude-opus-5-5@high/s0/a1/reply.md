The solution has three stages: a recursive-descent parser that also validates the pattern, a Glushkov (position) automaton with no epsilon transitions, and a bitset simulation.

**1. Parser and validation.** The parser follows the grammar directly and rejects every invalid case listed in the statement:
- unbalanced parentheses;
- a quantifier, `}` or `]` where an atom is expected;
- an incomplete `{...}` bound, a bound above 100, or `m > n`;
- a bad or trailing escape;
- an empty class, an unterminated class, or a reversed range.

Bound values are capped while reading digits, so very long numbers cannot overflow. Each class becomes a 128-bit mask over ASCII codes. A negated class is the complement within the printable range 32–126.

**2. Automaton construction.** Each literal, escape, dot or class occurrence becomes one position. While building, the code computes `first`, `last`, `nullable` and the `follow` sets as fixed 1024-bit bitsets. Quantifiers are expanded as copies of the sub-expression:
- `X{m,n}` becomes `m` copies of `X` followed by `n−m` optional copies.
- `X{m,}` becomes `m−1` copies followed by `X+`.
- `X+` is built as a single copy of `X` whose `last` positions loop back to its `first` positions.

None of these uses more positions than the statement's rewriting, so a valid pattern has at most 1 000 positions. Because there are no epsilon transitions, runs of empty groups or nullable sub-expressions add no work per input character.

**3. Matching.** The automaton is built only when `k > 0`, and it precomputes one position mask per character. For each subject:
- The set of active positions is advanced one character at a time: the candidates are `first` on the first step, otherwise the union of the active positions' `follow` sets; this is then intersected with the character's mask.
- The scan stops early with `NO` if the set becomes empty.
- At the end, the answer is `YES` if the set meets `last`. An empty subject matches when the root is nullable.

Each character costs about one 16-word OR per active position. With the statement's `(size+1) × length` limit, this is roughly 3×10⁷ word operations at most, so backtracking-hostile patterns like `(a*)*b` cost nothing extra.

```go
package main

import (
	"bufio"
	"io"
	"math/bits"
	"os"
	"strconv"
)

type Bits [16]uint64

const (
	KChar = iota
	KCat
	KAlt
	KRep
)

type Node struct {
	kind     int
	mask     [2]uint64
	children []*Node
	min, max int
}

type parseErr struct{}

var pat []byte
var pos int

func fail() { panic(parseErr{}) }

func isEscapable(c byte) bool {
	switch c {
	case '\\', '.', '[', ']', '(', ')', '|', '*', '+', '?', '{', '}', '^', '-':
		return true
	}
	return false
}

func parseRegex() *Node {
	alt := &Node{kind: KAlt}
	alt.children = append(alt.children, parseBranch())
	for pos < len(pat) && pat[pos] == '|' {
		pos++
		alt.children = append(alt.children, parseBranch())
	}
	return alt
}

func parseBranch() *Node {
	cat := &Node{kind: KCat}
	for pos < len(pat) && pat[pos] != '|' && pat[pos] != ')' {
		cat.children = append(cat.children, parsePiece())
	}
	return cat
}

func setBit(m *[2]uint64, c int) { m[c>>6] |= 1 << uint(c&63) }

func parseNum() int {
	if pos >= len(pat) || pat[pos] < '0' || pat[pos] > '9' {
		fail()
	}
	v := 0
	for pos < len(pat) && pat[pos] >= '0' && pat[pos] <= '9' {
		v = v*10 + int(pat[pos]-'0')
		if v > 1000 {
			v = 1001
		}
		pos++
	}
	return v
}

func readClassChar() int {
	if pos >= len(pat) {
		fail()
	}
	c := pat[pos]
	if c == '\\' {
		pos++
		if pos >= len(pat) || !isEscapable(pat[pos]) {
			fail()
		}
		c = pat[pos]
		pos++
		return int(c)
	}
	pos++
	return int(c)
}

func parseClass() *Node {
	// pos after '['
	neg := false
	if pos < len(pat) && pat[pos] == '^' {
		neg = true
		pos++
	}
	var m [2]uint64
	items := 0
	for {
		if pos >= len(pat) {
			fail()
		}
		if pat[pos] == ']' {
			pos++
			break
		}
		x := readClassChar()
		y := x
		if pos+1 < len(pat) && pat[pos] == '-' && pat[pos+1] != ']' {
			pos++
			y = readClassChar()
			if y < x {
				fail()
			}
		}
		for c := x; c <= y; c++ {
			setBit(&m, c)
		}
		items++
	}
	if items == 0 {
		fail()
	}
	if neg {
		var r [2]uint64
		for c := 32; c <= 126; c++ {
			if m[c>>6]>>(uint(c&63))&1 == 0 {
				setBit(&r, c)
			}
		}
		m = r
	}
	return &Node{kind: KChar, mask: m}
}

func parsePiece() *Node {
	c := pat[pos]
	var atom *Node
	switch c {
	case '*', '+', '?', '{', '}', ']':
		fail()
	case '(':
		pos++
		atom = parseRegex()
		if pos >= len(pat) || pat[pos] != ')' {
			fail()
		}
		pos++
	case '.':
		pos++
		var m [2]uint64
		for ch := 32; ch <= 126; ch++ {
			setBit(&m, ch)
		}
		atom = &Node{kind: KChar, mask: m}
	case '\\':
		pos++
		if pos >= len(pat) || !isEscapable(pat[pos]) {
			fail()
		}
		var m [2]uint64
		setBit(&m, int(pat[pos]))
		pos++
		atom = &Node{kind: KChar, mask: m}
	case '[':
		pos++
		atom = parseClass()
	default:
		pos++
		var m [2]uint64
		setBit(&m, int(c))
		atom = &Node{kind: KChar, mask: m}
	}
	for pos < len(pat) {
		q := pat[pos]
		mn, mx := 0, 0
		if q == '*' {
			mn, mx = 0, -1
			pos++
		} else if q == '+' {
			mn, mx = 1, -1
			pos++
		} else if q == '?' {
			mn, mx = 0, 1
			pos++
		} else if q == '{' {
			pos++
			mn = parseNum()
			if pos >= len(pat) {
				fail()
			}
			if pat[pos] == '}' {
				pos++
				mx = mn
			} else if pat[pos] == ',' {
				pos++
				if pos < len(pat) && pat[pos] == '}' {
					pos++
					mx = -1
				} else {
					mx = parseNum()
					if pos >= len(pat) || pat[pos] != '}' {
						fail()
					}
					pos++
				}
			} else {
				fail()
			}
			if mn > 100 || mx > 100 {
				fail()
			}
			if mx != -1 && mn > mx {
				fail()
			}
		} else {
			break
		}
		atom = &Node{kind: KRep, children: []*Node{atom}, min: mn, max: mx}
	}
	return atom
}

func parse(p []byte) (root *Node, ok bool) {
	pat = p
	pos = 0
	defer func() {
		if r := recover(); r != nil {
			if _, is := r.(parseErr); is {
				root = nil
				ok = false
				return
			}
			panic(r)
		}
	}()
	root = parseRegex()
	if pos != len(pat) {
		return nil, false
	}
	return root, true
}

// Glushkov
type Res struct {
	first, last Bits
	null        bool
}

var follow []Bits
var pmask [][2]uint64

func orInto(a *Bits, b *Bits) {
	for i := 0; i < 16; i++ {
		a[i] |= b[i]
	}
}

func addFollow(from *Bits, to *Bits) {
	for w := 0; w < 16; w++ {
		x := from[w]
		for x != 0 {
			t := bits.TrailingZeros64(x)
			x &= x - 1
			orInto(&follow[w*64+t], to)
		}
	}
}

func emptyRes() Res { return Res{null: true} }

func concat(a Res, b Res) Res {
	addFollow(&a.last, &b.first)
	var r Res
	r.first = a.first
	if a.null {
		orInto(&r.first, &b.first)
	}
	r.last = b.last
	if b.null {
		orInto(&r.last, &a.last)
	}
	r.null = a.null && b.null
	return r
}

func build(n *Node) Res {
	switch n.kind {
	case KChar:
		p := len(follow)
		follow = append(follow, Bits{})
		pmask = append(pmask, n.mask)
		var r Res
		r.first[p>>6] |= 1 << uint(p&63)
		r.last = r.first
		return r
	case KCat:
		acc := emptyRes()
		for _, c := range n.children {
			acc = concat(acc, build(c))
		}
		return acc
	case KAlt:
		var r Res
		for i, c := range n.children {
			x := build(c)
			if i == 0 {
				r = x
			} else {
				orInto(&r.first, &x.first)
				orInto(&r.last, &x.last)
				r.null = r.null || x.null
			}
		}
		return r
	case KRep:
		ch := n.children[0]
		if n.max == -1 {
			acc := emptyRes()
			cnt := n.min - 1
			if cnt < 0 {
				cnt = 0
			}
			for i := 0; i < cnt; i++ {
				acc = concat(acc, build(ch))
			}
			x := build(ch)
			addFollow(&x.last, &x.first)
			if n.min == 0 {
				x.null = true
			}
			return concat(acc, x)
		}
		acc := emptyRes()
		for i := 0; i < n.min; i++ {
			acc = concat(acc, build(ch))
		}
		for i := n.min; i < n.max; i++ {
			x := build(ch)
			x.null = true
			acc = concat(acc, x)
		}
		return acc
	}
	return emptyRes()
}

func main() {
	data, _ := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<20))
	var lines [][]byte
	start := 0
	for i, c := range data {
		if c == '\n' {
			lines = append(lines, data[start:i])
			start = i + 1
		}
	}
	if start < len(data) {
		lines = append(lines, data[start:])
	}
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	li := 0
	for li < len(lines) {
		p := lines[li]
		li++
		if li >= len(lines) {
			break
		}
		k, _ := strconv.Atoi(string(lines[li]))
		li++
		subs := lines[li : li+k]
		li += k
		root, ok := parse(p)
		if !ok {
			w.WriteString("INVALID\n")
			continue
		}
		if k == 0 {
			continue
		}
		follow = follow[:0]
		pmask = pmask[:0]
		res := build(root)
		np := len(follow)
		var cm [128]Bits
		for q := 0; q < np; q++ {
			m := pmask[q]
			for c := 32; c <= 126; c++ {
				if m[c>>6]>>(uint(c&63))&1 != 0 {
					cm[c][q>>6] |= 1 << uint(q&63)
				}
			}
		}
		for _, s := range subs {
			if len(s) == 0 {
				if res.null {
					w.WriteString("YES\n")
				} else {
					w.WriteString("NO\n")
				}
				continue
			}
			var S Bits
			alive := true
			for i := 0; i < len(s); i++ {
				c := s[i]
				var C Bits
				if i == 0 {
					C = res.first
				} else {
					for wd := 0; wd < 16; wd++ {
						x := S[wd]
						for x != 0 {
							t := bits.TrailingZeros64(x)
							x &= x - 1
							orInto(&C, &follow[wd*64+t])
						}
					}
				}
				any := uint64(0)
				msk := &cm[c&127]
				for wd := 0; wd < 16; wd++ {
					S[wd] = C[wd] & msk[wd]
					any |= S[wd]
				}
				if any == 0 {
					alive = false
					break
				}
			}
			ans := false
			if alive {
				for wd := 0; wd < 16; wd++ {
					if S[wd]&res.last[wd] != 0 {
						ans = true
						break
					}
				}
			}
			if ans {
				w.WriteString("YES\n")
			} else {
				w.WriteString("NO\n")
			}
		}
	}
}
```