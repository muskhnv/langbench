```go
package main

import (
	"bufio"
	"errors"
	"math/big"
	"os"
	"strings"
)

const (
	tkNum = iota
	tkName
	tkOp
)

type token struct {
	kind int
	text string
}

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
			if j+1 < n && s[j] == '.' && isDigit(s[j+1]) {
				j++
				for j < n && isDigit(s[j]) {
					j++
				}
			}
			toks = append(toks, token{tkNum, s[i:j]})
			i = j
		case isLetter(c):
			j := i
			for j < n && (isLetter(s[j]) || isDigit(s[j])) {
				j++
			}
			toks = append(toks, token{tkName, s[i:j]})
			i = j
		case strings.IndexByte("+-*/^()=:", c) >= 0:
			toks = append(toks, token{tkOp, string(c)})
			i++
		default:
			return nil, false
		}
	}
	return toks, true
}

type synErr struct{}

const (
	nNum = iota
	nVar
	nNeg
	nBin
	nPow
	nFunc
)

type node struct {
	kind int
	val  *big.Rat
	name string
	op   byte
	l, r *node
}

type parser struct {
	toks []token
	pos  int
}

func (p *parser) fail() { panic(synErr{}) }

func (p *parser) peekOp(s string) bool {
	return p.pos < len(p.toks) && p.toks[p.pos].kind == tkOp && p.toks[p.pos].text == s
}

func (p *parser) expectOp(s string) {
	if !p.peekOp(s) {
		p.fail()
	}
	p.pos++
}

func numNode(text string) *node {
	idx := strings.IndexByte(text, '.')
	var digits string
	scale := 0
	if idx < 0 {
		digits = text
	} else {
		digits = text[:idx] + text[idx+1:]
		scale = len(text) - idx - 1
	}
	num := new(big.Int)
	num.SetString(digits, 10)
	den := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(scale)), nil)
	v := new(big.Rat).SetFrac(num, den)
	return &node{kind: nNum, val: v}
}

func (p *parser) parseExpr() *node {
	l := p.parseTerm()
	for p.peekOp("+") || p.peekOp("-") {
		op := p.toks[p.pos].text[0]
		p.pos++
		r := p.parseTerm()
		l = &node{kind: nBin, op: op, l: l, r: r}
	}
	return l
}

func (p *parser) parseTerm() *node {
	l := p.parseFactor()
	for p.peekOp("*") || p.peekOp("/") {
		op := p.toks[p.pos].text[0]
		p.pos++
		r := p.parseFactor()
		l = &node{kind: nBin, op: op, l: l, r: r}
	}
	return l
}

func (p *parser) parseFactor() *node {
	if p.peekOp("-") {
		p.pos++
		return &node{kind: nNeg, l: p.parseFactor()}
	}
	return p.parsePower()
}

func (p *parser) parsePower() *node {
	a := p.parseAtom()
	if p.peekOp("^") {
		p.pos++
		b := p.parseFactor()
		return &node{kind: nPow, l: a, r: b}
	}
	return a
}

func (p *parser) parseAtom() *node {
	if p.pos >= len(p.toks) {
		p.fail()
	}
	t := p.toks[p.pos]
	switch t.kind {
	case tkNum:
		p.pos++
		return numNode(t.text)
	case tkName:
		p.pos++
		if isFunc(t.text) {
			p.expectOp("(")
			arg := p.parseExpr()
			p.expectOp(")")
			return &node{kind: nFunc, name: t.text, l: arg}
		}
		return &node{kind: nVar, name: t.text}
	case tkOp:
		if t.text == "(" {
			p.pos++
			e := p.parseExpr()
			p.expectOp(")")
			return e
		}
	}
	p.fail()
	return nil
}

type stmt struct {
	assign bool
	name   string
	e      *node
	places int
}

func parseStatement(toks []token) (st stmt, ok bool) {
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
	st.places = -1
	if len(toks) >= 2 && toks[0].kind == tkName && !isFunc(toks[0].text) &&
		toks[1].kind == tkOp && toks[1].text == "=" {
		st.assign = true
		st.name = toks[0].text
		p.pos = 2
		st.e = p.parseExpr()
	} else {
		st.e = p.parseExpr()
		if p.peekOp(":") {
			p.pos++
			if p.pos >= len(toks) || toks[p.pos].kind != tkNum || strings.IndexByte(toks[p.pos].text, '.') >= 0 {
				p.fail()
			}
			v := new(big.Int)
			v.SetString(toks[p.pos].text, 10)
			if v.Cmp(big.NewInt(100)) > 0 {
				p.fail()
			}
			st.places = int(v.Int64())
			p.pos++
		}
	}
	if p.pos != len(toks) {
		p.fail()
	}
	return st, true
}

func pow10(k int) *big.Int {
	return new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(k)), nil)
}

func floorRat(a *big.Rat) *big.Int {
	return new(big.Int).Div(a.Num(), a.Denom())
}

func roundRat(a *big.Rat) *big.Int {
	n := new(big.Int).Abs(a.Num())
	d := a.Denom()
	num := new(big.Int).Lsh(n, 1)
	num.Add(num, d)
	den := new(big.Int).Lsh(d, 1)
	q := new(big.Int).Div(num, den)
	if a.Sign() < 0 {
		q.Neg(q)
	}
	return q
}

func eval(n *node, vars map[string]*big.Rat) (*big.Rat, error) {
	switch n.kind {
	case nNum:
		return n.val, nil
	case nVar:
		v, ok := vars[n.name]
		if !ok {
			return nil, errors.New("undefined variable " + n.name)
		}
		return v, nil
	case nNeg:
		v, err := eval(n.l, vars)
		if err != nil {
			return nil, err
		}
		return new(big.Rat).Neg(v), nil
	case nBin:
		l, err := eval(n.l, vars)
		if err != nil {
			return nil, err
		}
		r, err := eval(n.r, vars)
		if err != nil {
			return nil, err
		}
		switch n.op {
		case '+':
			return new(big.Rat).Add(l, r), nil
		case '-':
			return new(big.Rat).Sub(l, r), nil
		case '*':
			return new(big.Rat).Mul(l, r), nil
		default:
			if r.Sign() == 0 {
				return nil, errors.New("division by zero")
			}
			return new(big.Rat).Quo(l, r), nil
		}
	case nPow:
		a, err := eval(n.l, vars)
		if err != nil {
			return nil, err
		}
		b, err := eval(n.r, vars)
		if err != nil {
			return nil, err
		}
		if !b.IsInt() {
			return nil, errors.New("non-integer exponent")
		}
		bn := b.Num()
		if !bn.IsInt64() {
			return nil, errors.New("exponent too large")
		}
		e := bn.Int64()
		ae := e
		if ae < 0 {
			ae = -ae
		}
		if ae > 1000 {
			return nil, errors.New("exponent too large")
		}
		if e == 0 {
			return new(big.Rat).SetInt64(1), nil
		}
		if a.Sign() == 0 && e < 0 {
			return nil, errors.New("division by zero")
		}
		numPow := new(big.Int).Exp(new(big.Int).Abs(a.Num()), big.NewInt(ae), nil)
		if a.Sign() < 0 && ae%2 == 1 {
			numPow.Neg(numPow)
		}
		denPow := new(big.Int).Exp(a.Denom(), big.NewInt(ae), nil)
		p := new(big.Rat).SetFrac(numPow, denPow)
		if e < 0 {
			p = new(big.Rat).Inv(p)
		}
		return p, nil
	case nFunc:
		v, err := eval(n.l, vars)
		if err != nil {
			return nil, err
		}
		switch n.name {
		case "floor":
			return new(big.Rat).SetInt(floorRat(v)), nil
		case "ceil":
			nn := new(big.Int).Neg(v.Num())
			q := new(big.Int).Div(nn, v.Denom())
			q.Neg(q)
			return new(big.Rat).SetInt(q), nil
		case "round":
			return new(big.Rat).SetInt(roundRat(v)), nil
		case "abs":
			return new(big.Rat).Abs(v), nil
		case "num":
			return new(big.Rat).SetInt(new(big.Int).Set(v.Num())), nil
		case "den":
			return new(big.Rat).SetInt(new(big.Int).Set(v.Denom())), nil
		}
	}
	return nil, errors.New("syntax")
}

func fmtRat(r *big.Rat) string {
	if r.IsInt() {
		return r.Num().String()
	}
	return r.Num().String() + "/" + r.Denom().String()
}

func fmtPlaces(v *big.Rat, k int) string {
	p10 := pow10(k)
	t := new(big.Rat).Mul(v, new(big.Rat).SetInt(p10))
	n := roundRat(t)
	neg := n.Sign() < 0
	m := new(big.Int).Abs(n)
	ip := new(big.Int)
	fp := new(big.Int)
	ip.QuoRem(m, p10, fp)
	s := ""
	if neg {
		s = "-"
	}
	s += ip.String()
	if k > 0 {
		f := fp.String()
		for len(f) < k {
			f = "0" + f
		}
		s += "." + f
	}
	return s
}

func process(line string, vars map[string]*big.Rat) (string, bool) {
	toks, ok := tokenize(line)
	if !ok {
		return "ERROR syntax", true
	}
	if len(toks) == 0 {
		return "", false
	}
	st, ok := parseStatement(toks)
	if !ok {
		return "ERROR syntax", true
	}
	v, err := eval(st.e, vars)
	if err != nil {
		return "ERROR " + err.Error(), true
	}
	if st.assign {
		vars[st.name] = v
		return fmtRat(v), true
	}
	if st.places >= 0 {
		return fmtPlaces(v, st.places), true
	}
	return fmtRat(v), true
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<16), 1<<22)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	vars := map[string]*big.Rat{}
	for sc.Scan() {
		line := strings.TrimRight(sc.Text(), "\r")
		out, pr := process(line, vars)
		if pr {
			w.WriteString(out)
			w.WriteByte('\n')
		}
	}
}
```