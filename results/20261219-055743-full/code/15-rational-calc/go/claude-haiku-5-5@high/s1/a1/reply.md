```go
package main

import (
	"bufio"
	"math/big"
	"os"
	"strings"
)

const (
	tNum = iota
	tName
	tOp
	tEOF
)

type token struct {
	kind int
	text string
	dot  bool
	op   byte
}

const (
	nNum = iota
	nVar
	nNeg
	nAdd
	nSub
	nMul
	nDiv
	nPow
	nFn
)

type node struct {
	kind int
	val  *big.Rat
	name string
	fn   string
	l, r *node
}

type synErr struct{}
type evalErr string

var vars = map[string]*big.Rat{}

func isDigit(c byte) bool  { return c >= '0' && c <= '9' }
func isLetter(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }

func isFunc(s string) bool {
	switch s {
	case "floor", "ceil", "round", "abs", "num", "den":
		return true
	}
	return false
}

func tokenize(s string) ([]token, bool) {
	var toks []token
	i, n := 0, len(s)
	for i < n {
		c := s[i]
		switch {
		case c == ' ' || c == '\t':
			i++
		case isDigit(c):
			j := i
			for j < n && isDigit(s[j]) {
				j++
			}
			dot := false
			if j+1 < n && s[j] == '.' && isDigit(s[j+1]) {
				dot = true
				j++
				for j < n && isDigit(s[j]) {
					j++
				}
			}
			toks = append(toks, token{kind: tNum, text: s[i:j], dot: dot})
			i = j
		case isLetter(c):
			j := i
			for j < n && (isLetter(s[j]) || isDigit(s[j])) {
				j++
			}
			toks = append(toks, token{kind: tName, text: s[i:j]})
			i = j
		case strings.IndexByte("+-*/^()=:", c) >= 0:
			toks = append(toks, token{kind: tOp, op: c})
			i++
		default:
			return nil, false
		}
	}
	return toks, true
}

func parseNumber(text string, dot bool) *big.Rat {
	if !dot {
		n, _ := new(big.Int).SetString(text, 10)
		return new(big.Rat).SetInt(n)
	}
	idx := strings.IndexByte(text, '.')
	digits := text[:idx] + text[idx+1:]
	frac := len(text) - idx - 1
	n, _ := new(big.Int).SetString(digits, 10)
	d := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(frac)), nil)
	return new(big.Rat).SetFrac(n, d)
}

type parser struct {
	toks []token
	pos  int
}

func (p *parser) peek() token {
	if p.pos < len(p.toks) {
		return p.toks[p.pos]
	}
	return token{kind: tEOF}
}

func (p *parser) isOp(c byte) bool {
	t := p.peek()
	return t.kind == tOp && t.op == c
}

func (p *parser) expectOp(c byte) {
	if !p.isOp(c) {
		panic(synErr{})
	}
	p.pos++
}

func (p *parser) atEnd() bool { return p.pos >= len(p.toks) }

func (p *parser) parseExpr() *node {
	n := p.parseTerm()
	for {
		if p.isOp('+') {
			p.pos++
			r := p.parseTerm()
			n = &node{kind: nAdd, l: n, r: r}
		} else if p.isOp('-') {
			p.pos++
			r := p.parseTerm()
			n = &node{kind: nSub, l: n, r: r}
		} else {
			break
		}
	}
	return n
}

func (p *parser) parseTerm() *node {
	n := p.parseFactor()
	for {
		if p.isOp('*') {
			p.pos++
			r := p.parseFactor()
			n = &node{kind: nMul, l: n, r: r}
		} else if p.isOp('/') {
			p.pos++
			r := p.parseFactor()
			n = &node{kind: nDiv, l: n, r: r}
		} else {
			break
		}
	}
	return n
}

func (p *parser) parseFactor() *node {
	if p.isOp('-') {
		p.pos++
		return &node{kind: nNeg, l: p.parseFactor()}
	}
	return p.parsePower()
}

func (p *parser) parsePower() *node {
	a := p.parseAtom()
	if p.isOp('^') {
		p.pos++
		b := p.parseFactor()
		return &node{kind: nPow, l: a, r: b}
	}
	return a
}

func (p *parser) parseAtom() *node {
	t := p.peek()
	switch t.kind {
	case tNum:
		p.pos++
		return &node{kind: nNum, val: parseNumber(t.text, t.dot)}
	case tName:
		if isFunc(t.text) {
			p.pos++
			p.expectOp('(')
			e := p.parseExpr()
			p.expectOp(')')
			return &node{kind: nFn, fn: t.text, l: e}
		}
		p.pos++
		return &node{kind: nVar, name: t.text}
	case tOp:
		if t.op == '(' {
			p.pos++
			e := p.parseExpr()
			p.expectOp(')')
			return e
		}
	}
	panic(synErr{})
}

type stmt struct {
	assign    bool
	name      string
	expr      *node
	hasPlaces bool
	places    int
}

func parseLine(toks []token) (st stmt, ok bool) {
	defer func() {
		if r := recover(); r != nil {
			if _, is := r.(synErr); is {
				ok = false
				return
			}
			panic(r)
		}
	}()
	p := &parser{toks: toks}
	if len(toks) >= 2 && toks[0].kind == tName && !isFunc(toks[0].text) &&
		toks[1].kind == tOp && toks[1].op == '=' {
		st.assign = true
		st.name = toks[0].text
		p.pos = 2
	}
	st.expr = p.parseExpr()
	if !st.assign && p.isOp(':') {
		p.pos++
		t := p.peek()
		if t.kind != tNum || t.dot {
			panic(synErr{})
		}
		p.pos++
		v, _ := new(big.Int).SetString(t.text, 10)
		if v.Cmp(big.NewInt(100)) > 0 {
			panic(synErr{})
		}
		st.hasPlaces = true
		st.places = int(v.Int64())
	}
	if !p.atEnd() {
		panic(synErr{})
	}
	return st, true
}

func roundInt(r *big.Rat) *big.Int {
	n := new(big.Int).Abs(r.Num())
	d := new(big.Int).Set(r.Denom())
	twoN := new(big.Int).Lsh(n, 1)
	twoN.Add(twoN, d)
	twoD := new(big.Int).Lsh(d, 1)
	q := new(big.Int).Div(twoN, twoD)
	if r.Sign() < 0 {
		q.Neg(q)
	}
	return q
}

func powRat(a, b *big.Rat) *big.Rat {
	if !b.IsInt() {
		panic(evalErr("non-integer exponent"))
	}
	bn := new(big.Int).Set(b.Num())
	ab := new(big.Int).Abs(bn)
	if ab.Cmp(big.NewInt(1000)) > 0 {
		panic(evalErr("exponent too large"))
	}
	if a.Sign() == 0 && bn.Sign() < 0 {
		panic(evalErr("division by zero"))
	}
	pn := new(big.Int).Exp(new(big.Int).Set(a.Num()), ab, nil)
	pd := new(big.Int).Exp(new(big.Int).Set(a.Denom()), ab, nil)
	r := new(big.Rat)
	if bn.Sign() >= 0 {
		r.SetFrac(pn, pd)
	} else {
		r.SetFrac(pd, pn)
	}
	return r
}

func fnRat(name string, a *big.Rat) *big.Rat {
	switch name {
	case "floor":
		q := new(big.Int).Div(new(big.Int).Set(a.Num()), new(big.Int).Set(a.Denom()))
		return new(big.Rat).SetInt(q)
	case "ceil":
		nn := new(big.Int).Neg(a.Num())
		q := new(big.Int).Div(nn, new(big.Int).Set(a.Denom()))
		q.Neg(q)
		return new(big.Rat).SetInt(q)
	case "round":
		return new(big.Rat).SetInt(roundInt(a))
	case "abs":
		return new(big.Rat).Abs(a)
	case "num":
		return new(big.Rat).SetInt(new(big.Int).Set(a.Num()))
	case "den":
		return new(big.Rat).SetInt(new(big.Int).Set(a.Denom()))
	}
	panic(evalErr("unknown function"))
}

func eval(n *node) *big.Rat {
	switch n.kind {
	case nNum:
		return new(big.Rat).Set(n.val)
	case nVar:
		v, ok := vars[n.name]
		if !ok {
			panic(evalErr("undefined variable " + n.name))
		}
		return new(big.Rat).Set(v)
	case nNeg:
		a := eval(n.l)
		return new(big.Rat).Neg(a)
	case nAdd:
		a := eval(n.l)
		b := eval(n.r)
		return new(big.Rat).Add(a, b)
	case nSub:
		a := eval(n.l)
		b := eval(n.r)
		return new(big.Rat).Sub(a, b)
	case nMul:
		a := eval(n.l)
		b := eval(n.r)
		return new(big.Rat).Mul(a, b)
	case nDiv:
		a := eval(n.l)
		b := eval(n.r)
		if b.Sign() == 0 {
			panic(evalErr("division by zero"))
		}
		return new(big.Rat).Quo(a, b)
	case nPow:
		a := eval(n.l)
		b := eval(n.r)
		return powRat(a, b)
	case nFn:
		a := eval(n.l)
		return fnRat(n.fn, a)
	}
	panic(evalErr("internal"))
}

func evalTop(n *node) (v *big.Rat, errMsg string) {
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(evalErr); ok {
				errMsg = string(e)
				v = nil
				return
			}
			panic(r)
		}
	}()
	return eval(n), ""
}

func fmtRat(r *big.Rat) string {
	if r.IsInt() {
		return r.Num().String()
	}
	return r.Num().String() + "/" + r.Denom().String()
}

func fmtPlaces(a *big.Rat, k int) string {
	p10 := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(k)), nil)
	m := new(big.Rat).Mul(a, new(big.Rat).SetInt(p10))
	N := roundInt(m)
	neg := N.Sign() < 0
	absN := new(big.Int).Abs(N)
	rem := new(big.Int)
	ip, fp := new(big.Int).QuoRem(absN, p10, rem)
	s := ip.String()
	if k > 0 {
		fs := fp.String()
		for len(fs) < k {
			fs = "0" + fs
		}
		s += "." + fs
	}
	if neg {
		s = "-" + s
	}
	return s
}

func process(line string) string {
	toks, ok := tokenize(line)
	if !ok {
		return "ERROR syntax"
	}
	st, ok := parseLine(toks)
	if !ok {
		return "ERROR syntax"
	}
	val, msg := evalTop(st.expr)
	if msg != "" {
		return "ERROR " + msg
	}
	if st.assign {
		vars[st.name] = new(big.Rat).Set(val)
		return fmtRat(val)
	}
	if st.hasPlaces {
		return fmtPlaces(val, st.places)
	}
	return fmtRat(val)
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<16), 1<<22)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for sc.Scan() {
		line := strings.TrimRight(sc.Text(), "\r")
		if strings.Trim(line, " \t") == "" {
			continue
		}
		w.WriteString(process(line))
		w.WriteByte('\n')
	}
}
```