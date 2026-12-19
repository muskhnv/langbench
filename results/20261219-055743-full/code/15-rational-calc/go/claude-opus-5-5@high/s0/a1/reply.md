Approach:

1. **Tokenize** each line. Any character outside the token rules makes the line `ERROR syntax`. A `.` counts as part of a NUMBER only when a digit follows it.
2. **Parse** with recursive descent that follows the grammar exactly:
   - A statement is an assignment only when it starts with a non-function NAME followed by `=`.
   - `: K` is accepted only as the last part of a plain expression.
   - Any leftover token is a syntax error.
3. **Evaluate** the syntax tree depth first, left before right, with `math/big.Rat`. It keeps values in lowest terms, and Go's GCD is subquadratic, so 2000-digit reductions are fast enough.
4. **Powers** run the checks in the required order: non-integer, then `|b| > 1000`, then zero base with negative exponent. The numerator and denominator are raised separately and stay coprime, so no extra reduction is needed.
5. **Rounding**:
   - `floor` uses Euclidean division, which equals floor division because the denominator is positive.
   - `ceil(a)` is `-floor(-a)`.
   - `round` computes `floor((2|p| + q) / (2q))` and then restores the sign.
   - `: K` rounds `a·10^K` that way, then prints the integer part, a `.`, and the fraction zero-padded to K digits. A result that rounds to zero gets no minus sign.

```go
package main

import (
	"bufio"
	"io"
	"math/big"
	"os"
	"strings"
)

const (
	tNum = iota
	tName
	tOp
)

type token struct {
	kind   int
	s      string
	hasDot bool
	op     byte
}

var funcs = map[string]bool{"floor": true, "ceil": true, "round": true, "abs": true, "num": true, "den": true}

func isLetter(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }
func isDigit(c byte) bool  { return c >= '0' && c <= '9' }

func tokenize(line string) ([]token, bool) {
	var toks []token
	i := 0
	n := len(line)
	for i < n {
		c := line[i]
		if c == ' ' || c == '\t' {
			i++
			continue
		}
		if isDigit(c) {
			j := i
			for j < n && isDigit(line[j]) {
				j++
			}
			dot := false
			if j+1 < n && line[j] == '.' && isDigit(line[j+1]) {
				dot = true
				j++
				for j < n && isDigit(line[j]) {
					j++
				}
			}
			toks = append(toks, token{kind: tNum, s: line[i:j], hasDot: dot})
			i = j
			continue
		}
		if isLetter(c) {
			j := i
			for j < n && (isLetter(line[j]) || isDigit(line[j])) {
				j++
			}
			toks = append(toks, token{kind: tName, s: line[i:j]})
			i = j
			continue
		}
		if strings.IndexByte("+-*/^()=:", c) >= 0 {
			toks = append(toks, token{kind: tOp, op: c})
			i++
			continue
		}
		return nil, false
	}
	return toks, true
}

const (
	nNum = iota
	nVar
	nBin
	nNeg
	nFunc
)

type node struct {
	kind int
	val  *big.Rat
	name string
	op   byte
	l, r *node
}

type synErr struct{}

type parser struct {
	toks []token
	pos  int
}

func (p *parser) peekOp(c byte) bool {
	return p.pos < len(p.toks) && p.toks[p.pos].kind == tOp && p.toks[p.pos].op == c
}

func (p *parser) expect(c byte) {
	if !p.peekOp(c) {
		panic(synErr{})
	}
	p.pos++
}

func (p *parser) expr() *node {
	l := p.term()
	for p.peekOp('+') || p.peekOp('-') {
		op := p.toks[p.pos].op
		p.pos++
		r := p.term()
		l = &node{kind: nBin, op: op, l: l, r: r}
	}
	return l
}

func (p *parser) term() *node {
	l := p.factor()
	for p.peekOp('*') || p.peekOp('/') {
		op := p.toks[p.pos].op
		p.pos++
		r := p.factor()
		l = &node{kind: nBin, op: op, l: l, r: r}
	}
	return l
}

func (p *parser) factor() *node {
	if p.peekOp('-') {
		p.pos++
		f := p.factor()
		return &node{kind: nNeg, l: f}
	}
	return p.power()
}

func (p *parser) power() *node {
	a := p.atom()
	if p.peekOp('^') {
		p.pos++
		f := p.factor()
		return &node{kind: nBin, op: '^', l: a, r: f}
	}
	return a
}

func parseNumber(s string) *big.Rat {
	idx := strings.IndexByte(s, '.')
	digits := s
	fl := 0
	if idx >= 0 {
		digits = s[:idx] + s[idx+1:]
		fl = len(s) - idx - 1
	}
	nm := new(big.Int)
	nm.SetString(digits, 10)
	dn := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(fl)), nil)
	return new(big.Rat).SetFrac(nm, dn)
}

func (p *parser) atom() *node {
	if p.pos >= len(p.toks) {
		panic(synErr{})
	}
	t := p.toks[p.pos]
	switch t.kind {
	case tNum:
		p.pos++
		return &node{kind: nNum, val: parseNumber(t.s)}
	case tName:
		p.pos++
		if funcs[t.s] {
			p.expect('(')
			e := p.expr()
			p.expect(')')
			return &node{kind: nFunc, name: t.s, l: e}
		}
		return &node{kind: nVar, name: t.s}
	default:
		if t.op == '(' {
			p.pos++
			e := p.expr()
			p.expect(')')
			return e
		}
		panic(synErr{})
	}
}

type evalErr struct{ msg string }

var vars = map[string]*big.Rat{}

func floorRat(a *big.Rat) *big.Int {
	return new(big.Int).Div(a.Num(), a.Denom())
}

func roundRat(a *big.Rat) *big.Int {
	p := new(big.Int).Abs(a.Num())
	q := a.Denom()
	t := new(big.Int).Lsh(p, 1)
	t.Add(t, q)
	q2 := new(big.Int).Lsh(q, 1)
	t.Div(t, q2)
	if a.Sign() < 0 {
		t.Neg(t)
	}
	return t
}

func eval(n *node) *big.Rat {
	switch n.kind {
	case nNum:
		return n.val
	case nVar:
		v, ok := vars[n.name]
		if !ok {
			panic(evalErr{"undefined variable " + n.name})
		}
		return v
	case nNeg:
		v := eval(n.l)
		return new(big.Rat).Neg(v)
	case nFunc:
		v := eval(n.l)
		switch n.name {
		case "floor":
			return new(big.Rat).SetInt(floorRat(v))
		case "ceil":
			nv := new(big.Rat).Neg(v)
			f := floorRat(nv)
			f.Neg(f)
			return new(big.Rat).SetInt(f)
		case "round":
			return new(big.Rat).SetInt(roundRat(v))
		case "abs":
			return new(big.Rat).Abs(v)
		case "num":
			return new(big.Rat).SetInt(new(big.Int).Set(v.Num()))
		case "den":
			return new(big.Rat).SetInt(new(big.Int).Set(v.Denom()))
		}
	case nBin:
		a := eval(n.l)
		b := eval(n.r)
		switch n.op {
		case '+':
			return new(big.Rat).Add(a, b)
		case '-':
			return new(big.Rat).Sub(a, b)
		case '*':
			return new(big.Rat).Mul(a, b)
		case '/':
			if b.Sign() == 0 {
				panic(evalErr{"division by zero"})
			}
			return new(big.Rat).Quo(a, b)
		case '^':
			if !b.IsInt() {
				panic(evalErr{"non-integer exponent"})
			}
			e := b.Num()
			if new(big.Int).Abs(e).Cmp(big.NewInt(1000)) > 0 {
				panic(evalErr{"exponent too large"})
			}
			ei := e.Int64()
			if ei == 0 {
				return big.NewRat(1, 1)
			}
			if ei < 0 && a.Sign() == 0 {
				panic(evalErr{"division by zero"})
			}
			ae := ei
			if ae < 0 {
				ae = -ae
			}
			E := big.NewInt(ae)
			nm := new(big.Int).Exp(a.Num(), E, nil)
			dn := new(big.Int).Exp(a.Denom(), E, nil)
			var r *big.Rat
			if ei > 0 {
				r = new(big.Rat).SetFrac(nm, dn)
			} else {
				r = new(big.Rat).SetFrac(dn, nm)
			}
			return r
		}
	}
	return nil
}

func formatPlaces(v *big.Rat, k int) string {
	pw := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(k)), nil)
	x := new(big.Rat).Mul(v, new(big.Rat).SetInt(pw))
	r := roundRat(x)
	neg := r.Sign() < 0
	r.Abs(r)
	ip, fp := new(big.Int).QuoRem(r, pw, new(big.Int))
	var sb strings.Builder
	if neg {
		sb.WriteByte('-')
	}
	sb.WriteString(ip.String())
	if k > 0 {
		sb.WriteByte('.')
		fs := fp.String()
		for i := len(fs); i < k; i++ {
			sb.WriteByte('0')
		}
		sb.WriteString(fs)
	}
	return sb.String()
}

func process(line string) (out string, print bool) {
	if strings.Trim(line, " \t") == "" {
		return "", false
	}
	toks, ok := tokenize(line)
	if !ok || len(toks) == 0 {
		return "ERROR syntax", true
	}
	var root *node
	assign := ""
	places := -1
	synOK := func() (res bool) {
		defer func() {
			if r := recover(); r != nil {
				if _, ok := r.(synErr); ok {
					res = false
					return
				}
				panic(r)
			}
		}()
		p := &parser{toks: toks}
		if len(toks) >= 2 && toks[0].kind == tName && !funcs[toks[0].s] && toks[1].kind == tOp && toks[1].op == '=' {
			assign = toks[0].s
			p.pos = 2
			root = p.expr()
			if p.pos != len(toks) {
				return false
			}
			return true
		}
		root = p.expr()
		if p.pos == len(toks) {
			return true
		}
		if p.peekOp(':') {
			p.pos++
			if p.pos != len(toks)-1 {
				return false
			}
			t := toks[p.pos]
			if t.kind != tNum || t.hasDot {
				return false
			}
			v := new(big.Int)
			v.SetString(t.s, 10)
			if v.Cmp(big.NewInt(100)) > 0 {
				return false
			}
			places = int(v.Int64())
			return true
		}
		return false
	}()
	if !synOK {
		return "ERROR syntax", true
	}
	var val *big.Rat
	errMsg := ""
	func() {
		defer func() {
			if r := recover(); r != nil {
				if e, ok := r.(evalErr); ok {
					errMsg = e.msg
					return
				}
				panic(r)
			}
		}()
		val = eval(root)
	}()
	if errMsg != "" {
		return "ERROR " + errMsg, true
	}
	if assign != "" {
		vars[assign] = val
		return val.RatString(), true
	}
	if places >= 0 {
		return formatPlaces(val, places), true
	}
	return val.RatString(), true
}

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	lines := strings.Split(string(data), "\n")
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for _, l := range lines {
		out, pr := process(l)
		if pr {
			w.WriteString(out)
			w.WriteByte('\n')
		}
	}
}
```