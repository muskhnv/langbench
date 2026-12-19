```go
package main

import (
	"bufio"
	"fmt"
	"math/big"
	"os"
	"strings"
)

type tokKind int

const (
	tNum tokKind = iota
	tName
	tOp
)

type token struct {
	kind tokKind
	text string
}

type syntaxErr struct{}

type evalErr struct{ msg string }

func fail() { panic(syntaxErr{}) }

func throw(msg string) { panic(evalErr{msg}) }

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

func isAlpha(c byte) bool {
	return c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
}

func isFunc(s string) bool {
	switch s {
	case "floor", "ceil", "round", "abs", "num", "den":
		return true
	}
	return false
}

func tokenize(s string) ([]token, bool) {
	var toks []token
	i := 0
	n := len(s)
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
			toks = append(toks, token{tNum, s[i:j]})
			i = j
		case isAlpha(c):
			j := i
			for j < n && (isAlpha(s[j]) || isDigit(s[j])) {
				j++
			}
			toks = append(toks, token{tName, s[i:j]})
			i = j
		case strings.IndexByte("+-*/^()=:", c) >= 0:
			toks = append(toks, token{tOp, string(c)})
			i++
		default:
			return nil, false
		}
	}
	return toks, true
}

type node struct {
	op   byte // 'n' number, 'v' var, 'm' neg, 'f' func, '+','-','*','/','^'
	val  *big.Rat
	name string
	l, r *node
}

type parser struct {
	toks []token
	pos  int
}

func (p *parser) peekOp(s string) bool {
	return p.pos < len(p.toks) && p.toks[p.pos].kind == tOp && p.toks[p.pos].text == s
}

func parseNumber(text string) *big.Rat {
	intPart := text
	frac := ""
	if idx := strings.IndexByte(text, '.'); idx >= 0 {
		intPart = text[:idx]
		frac = text[idx+1:]
	}
	digits := intPart + frac
	n, ok := new(big.Int).SetString(digits, 10)
	if !ok {
		fail()
	}
	d := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(len(frac))), nil)
	return new(big.Rat).SetFrac(n, d)
}

func (p *parser) parseExpr() *node {
	l := p.parseTerm()
	for p.peekOp("+") || p.peekOp("-") {
		op := p.toks[p.pos].text
		p.pos++
		r := p.parseTerm()
		l = &node{op: op[0], l: l, r: r}
	}
	return l
}

func (p *parser) parseTerm() *node {
	l := p.parseFactor()
	for p.peekOp("*") || p.peekOp("/") {
		op := p.toks[p.pos].text
		p.pos++
		r := p.parseFactor()
		l = &node{op: op[0], l: l, r: r}
	}
	return l
}

func (p *parser) parseFactor() *node {
	if p.peekOp("-") {
		p.pos++
		return &node{op: 'm', l: p.parseFactor()}
	}
	return p.parsePower()
}

func (p *parser) parsePower() *node {
	a := p.parseAtom()
	if p.peekOp("^") {
		p.pos++
		e := p.parseFactor()
		return &node{op: '^', l: a, r: e}
	}
	return a
}

func (p *parser) parseAtom() *node {
	if p.pos >= len(p.toks) {
		fail()
	}
	t := p.toks[p.pos]
	switch t.kind {
	case tNum:
		p.pos++
		return &node{op: 'n', val: parseNumber(t.text)}
	case tName:
		if isFunc(t.text) {
			p.pos++
			if !p.peekOp("(") {
				fail()
			}
			p.pos++
			e := p.parseExpr()
			if !p.peekOp(")") {
				fail()
			}
			p.pos++
			return &node{op: 'f', name: t.text, l: e}
		}
		p.pos++
		return &node{op: 'v', name: t.text}
	case tOp:
		if t.text == "(" {
			p.pos++
			e := p.parseExpr()
			if !p.peekOp(")") {
				fail()
			}
			p.pos++
			return e
		}
	}
	fail()
	return nil
}

type stmt struct {
	kind   int // 0 expr, 1 assign, 2 places
	name   string
	e      *node
	places int
}

func parseLine(s string) (st stmt, ok bool) {
	toks, good := tokenize(s)
	if !good {
		return stmt{}, false
	}
	defer func() {
		if r := recover(); r != nil {
			if _, is := r.(syntaxErr); is {
				st = stmt{}
				ok = false
				return
			}
			panic(r)
		}
	}()
	p := &parser{toks: toks}
	if len(toks) >= 2 && toks[0].kind == tName && !isFunc(toks[0].text) &&
		toks[1].kind == tOp && toks[1].text == "=" {
		st.kind = 1
		st.name = toks[0].text
		p.pos = 2
		st.e = p.parseExpr()
	} else {
		st.e = p.parseExpr()
		if p.peekOp(":") {
			p.pos++
			if p.pos >= len(toks) || toks[p.pos].kind != tNum || strings.Contains(toks[p.pos].text, ".") {
				fail()
			}
			v, good2 := new(big.Int).SetString(toks[p.pos].text, 10)
			if !good2 || v.Cmp(big.NewInt(100)) > 0 {
				fail()
			}
			st.places = int(v.Int64())
			p.pos++
			st.kind = 2
		}
	}
	if p.pos != len(toks) {
		fail()
	}
	return st, true
}

func floorInt(p, q *big.Int) *big.Int {
	return new(big.Int).Div(p, q)
}

func roundInt(p, q *big.Int) *big.Int {
	neg := p.Sign() < 0
	a := new(big.Int).Abs(p)
	t := new(big.Int).Lsh(a, 1)
	t.Add(t, q)
	d := new(big.Int).Lsh(q, 1)
	r := new(big.Int).Div(t, d)
	if neg {
		r.Neg(r)
	}
	return r
}

func power(a, b *big.Rat) *big.Rat {
	if !b.IsInt() {
		throw("non-integer exponent")
	}
	if b.Num().CmpAbs(big.NewInt(1000)) > 0 {
		throw("exponent too large")
	}
	k := new(big.Int).Abs(b.Num())
	if b.Sign() >= 0 {
		num := new(big.Int).Exp(a.Num(), k, nil)
		den := new(big.Int).Exp(a.Denom(), k, nil)
		return new(big.Rat).SetFrac(num, den)
	}
	if a.Sign() == 0 {
		throw("division by zero")
	}
	P := new(big.Int).Exp(a.Num(), k, nil)
	Q := new(big.Int).Exp(a.Denom(), k, nil)
	return new(big.Rat).SetFrac(Q, P)
}

func applyFunc(name string, a *big.Rat) *big.Rat {
	switch name {
	case "floor":
		return new(big.Rat).SetInt(floorInt(a.Num(), a.Denom()))
	case "ceil":
		n := new(big.Int).Neg(a.Num())
		f := floorInt(n, a.Denom())
		f.Neg(f)
		return new(big.Rat).SetInt(f)
	case "round":
		return new(big.Rat).SetInt(roundInt(a.Num(), a.Denom()))
	case "abs":
		return new(big.Rat).Abs(a)
	case "num":
		return new(big.Rat).SetInt(new(big.Int).Set(a.Num()))
	case "den":
		return new(big.Rat).SetInt(new(big.Int).Set(a.Denom()))
	}
	return nil
}

func evalNode(n *node, vars map[string]*big.Rat) *big.Rat {
	switch n.op {
	case 'n':
		return new(big.Rat).Set(n.val)
	case 'v':
		v, ok := vars[n.name]
		if !ok {
			throw("undefined variable " + n.name)
		}
		return new(big.Rat).Set(v)
	case 'm':
		return new(big.Rat).Neg(evalNode(n.l, vars))
	case 'f':
		a := evalNode(n.l, vars)
		return applyFunc(n.name, a)
	}
	a := evalNode(n.l, vars)
	b := evalNode(n.r, vars)
	switch n.op {
	case '+':
		return new(big.Rat).Add(a, b)
	case '-':
		return new(big.Rat).Sub(a, b)
	case '*':
		return new(big.Rat).Mul(a, b)
	case '/':
		if b.Sign() == 0 {
			throw("division by zero")
		}
		return new(big.Rat).Quo(a, b)
	case '^':
		return power(a, b)
	}
	return nil
}

func run(st stmt, vars map[string]*big.Rat) (res string, errMsg string) {
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(evalErr); ok {
				res = ""
				errMsg = e.msg
				return
			}
			panic(r)
		}
	}()
	v := evalNode(st.e, vars)
	switch st.kind {
	case 0:
		return v.RatString(), ""
	case 1:
		vars[st.name] = new(big.Rat).Set(v)
		return v.RatString(), ""
	default:
		return formatPlaces(v, st.places), ""
	}
}

func formatPlaces(v *big.Rat, K int) string {
	scale := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(K)), nil)
	p := new(big.Int).Mul(v.Num(), scale)
	n := roundInt(p, v.Denom())
	neg := n.Sign() < 0
	m := new(big.Int).Abs(n).String()
	var sb strings.Builder
	if neg {
		sb.WriteByte('-')
	}
	if K == 0 {
		sb.WriteString(m)
	} else {
		for len(m) < K+1 {
			m = "0" + m
		}
		sb.WriteString(m[:len(m)-K])
		sb.WriteByte('.')
		sb.WriteString(m[len(m)-K:])
	}
	return sb.String()
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<16), 1<<22)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	vars := map[string]*big.Rat{}
	for sc.Scan() {
		line := strings.TrimRight(sc.Text(), "\r")
		if strings.Trim(line, " \t") == "" {
			continue
		}
		st, ok := parseLine(line)
		if !ok {
			fmt.Fprintln(w, "ERROR syntax")
			continue
		}
		res, msg := run(st, vars)
		if msg != "" {
			fmt.Fprintln(w, "ERROR "+msg)
		} else {
			fmt.Fprintln(w, res)
		}
	}
}
```