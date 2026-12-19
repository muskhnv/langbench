The program reads one line at a time and stores values as `big.Rat`, so every fraction stays exact and in lowest terms. The standard-library GCD it relies on is fast enough for the 2000-digit reductions the limits require. Each line goes through three steps:

1. **Tokenize.** Any character outside the token set, including a stray `.`, gives `ERROR syntax`. A number is read exactly as all its digits over `10^(digits after the point)`.
2. **Parse.** A recursive-descent parser follows the grammar exactly.
   - If the first two tokens are a non-function NAME and `=`, the line is an assignment.
   - Otherwise it is an expression, optionally followed by `: K`, where K has no `.` and is at most 100.
   - Any leftover tokens make the line a syntax error.
3. **Evaluate.** The tree is evaluated left operand first, and the first error stops the line. Each operation and the `: K` output work as follows:
   - **`^`:** the base is evaluated first, then the exponent. The checks run in the required order: non-integer, then `|b| > 1000`, then `0` to a negative power. The power is computed on numerator and denominator separately, which stay coprime.
   - **`floor`:** `big.Int.Div` (floored division for a positive denominator).
   - **`ceil`:** `-floor(-x)`.
   - **`round`:** sign × `floor((2|p| + q) / 2q)`, which rounds halves away from zero.
   - **`: K`:** computes `round(a·10^K)`, then prints the integer part and the remainder zero-padded to K digits. A minus sign is added only when the rounded value is negative.
   - **Assignment:** a variable is stored only after its right side evaluates successfully.

```go
package main

import (
	"bufio"
	"math/big"
	"os"
	"strings"
)

type tok struct {
	kind  byte // 'n' number, 'a' name, else operator char
	s     string
	val   *big.Rat
	isInt bool
}

type node struct {
	kind byte // 'n' num, 'v' var, 'b' binop, 'u' neg, 'f' func
	val  *big.Rat
	name string
	op   byte
	l, r *node
}

var funcs = map[string]bool{"floor": true, "ceil": true, "round": true, "abs": true, "num": true, "den": true}

func isDigit(c byte) bool  { return c >= '0' && c <= '9' }
func isLetter(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }

var ten = big.NewInt(10)

func tokenize(s string) ([]tok, bool) {
	var ts []tok
	i := 0
	for i < len(s) {
		c := s[i]
		if c == ' ' || c == '\t' {
			i++
			continue
		}
		if isDigit(c) {
			j := i
			for j < len(s) && isDigit(s[j]) {
				j++
			}
			intPart := s[i:j]
			frac := ""
			isInt := true
			if j+1 < len(s) && s[j] == '.' && isDigit(s[j+1]) {
				k := j + 1
				for k < len(s) && isDigit(s[k]) {
					k++
				}
				frac = s[j+1 : k]
				isInt = false
				j = k
			}
			n := new(big.Int)
			n.SetString(intPart+frac, 10)
			d := new(big.Int).Exp(ten, big.NewInt(int64(len(frac))), nil)
			r := new(big.Rat).SetFrac(n, d)
			ts = append(ts, tok{kind: 'n', s: s[i:j], val: r, isInt: isInt})
			i = j
			continue
		}
		if isLetter(c) {
			j := i
			for j < len(s) && (isLetter(s[j]) || isDigit(s[j])) {
				j++
			}
			ts = append(ts, tok{kind: 'a', s: s[i:j]})
			i = j
			continue
		}
		if strings.IndexByte("+-*/^()=:", c) >= 0 {
			ts = append(ts, tok{kind: c, s: string(c)})
			i++
			continue
		}
		return nil, false
	}
	return ts, true
}

type parser struct {
	ts  []tok
	p   int
	bad bool
}

func (p *parser) peek() byte {
	if p.p < len(p.ts) {
		return p.ts[p.p].kind
	}
	return 0
}

func (p *parser) expr() *node {
	l := p.term()
	if p.bad {
		return nil
	}
	for p.peek() == '+' || p.peek() == '-' {
		op := p.peek()
		p.p++
		r := p.term()
		if p.bad {
			return nil
		}
		l = &node{kind: 'b', op: op, l: l, r: r}
	}
	return l
}

func (p *parser) term() *node {
	l := p.factor()
	if p.bad {
		return nil
	}
	for p.peek() == '*' || p.peek() == '/' {
		op := p.peek()
		p.p++
		r := p.factor()
		if p.bad {
			return nil
		}
		l = &node{kind: 'b', op: op, l: l, r: r}
	}
	return l
}

func (p *parser) factor() *node {
	if p.peek() == '-' {
		p.p++
		f := p.factor()
		if p.bad {
			return nil
		}
		return &node{kind: 'u', l: f}
	}
	return p.power()
}

func (p *parser) power() *node {
	a := p.atom()
	if p.bad {
		return nil
	}
	if p.peek() == '^' {
		p.p++
		f := p.factor()
		if p.bad {
			return nil
		}
		return &node{kind: 'b', op: '^', l: a, r: f}
	}
	return a
}

func (p *parser) atom() *node {
	switch p.peek() {
	case 'n':
		t := p.ts[p.p]
		p.p++
		return &node{kind: 'n', val: t.val}
	case 'a':
		t := p.ts[p.p]
		p.p++
		if funcs[t.s] {
			if p.peek() != '(' {
				p.bad = true
				return nil
			}
			p.p++
			e := p.expr()
			if p.bad {
				return nil
			}
			if p.peek() != ')' {
				p.bad = true
				return nil
			}
			p.p++
			return &node{kind: 'f', name: t.s, l: e}
		}
		return &node{kind: 'v', name: t.s}
	case '(':
		p.p++
		e := p.expr()
		if p.bad {
			return nil
		}
		if p.peek() != ')' {
			p.bad = true
			return nil
		}
		p.p++
		return e
	}
	p.bad = true
	return nil
}

var vars = map[string]*big.Rat{}

func floorRat(a *big.Rat) *big.Int {
	return new(big.Int).Div(a.Num(), a.Denom())
}

func roundRat(a *big.Rat) *big.Int {
	p := new(big.Int).Abs(a.Num())
	q := a.Denom()
	n := new(big.Int).Lsh(p, 1)
	n.Add(n, q)
	d := new(big.Int).Lsh(q, 1)
	n.Div(n, d)
	if a.Sign() < 0 {
		n.Neg(n)
	}
	return n
}

func eval(n *node) (*big.Rat, string) {
	switch n.kind {
	case 'n':
		return n.val, ""
	case 'v':
		v, ok := vars[n.name]
		if !ok {
			return nil, "undefined variable " + n.name
		}
		return v, ""
	case 'u':
		v, e := eval(n.l)
		if e != "" {
			return nil, e
		}
		return new(big.Rat).Neg(v), ""
	case 'f':
		v, e := eval(n.l)
		if e != "" {
			return nil, e
		}
		switch n.name {
		case "floor":
			return new(big.Rat).SetInt(floorRat(v)), ""
		case "ceil":
			nv := new(big.Rat).Neg(v)
			f := floorRat(nv)
			f.Neg(f)
			return new(big.Rat).SetInt(f), ""
		case "round":
			return new(big.Rat).SetInt(roundRat(v)), ""
		case "abs":
			return new(big.Rat).Abs(v), ""
		case "num":
			return new(big.Rat).SetInt(new(big.Int).Set(v.Num())), ""
		case "den":
			return new(big.Rat).SetInt(new(big.Int).Set(v.Denom())), ""
		}
	case 'b':
		a, e := eval(n.l)
		if e != "" {
			return nil, e
		}
		b, e := eval(n.r)
		if e != "" {
			return nil, e
		}
		switch n.op {
		case '+':
			return new(big.Rat).Add(a, b), ""
		case '-':
			return new(big.Rat).Sub(a, b), ""
		case '*':
			return new(big.Rat).Mul(a, b), ""
		case '/':
			if b.Sign() == 0 {
				return nil, "division by zero"
			}
			return new(big.Rat).Quo(a, b), ""
		case '^':
			if !b.IsInt() {
				return nil, "non-integer exponent"
			}
			bi := b.Num()
			if new(big.Int).Abs(bi).Cmp(big.NewInt(1000)) > 0 {
				return nil, "exponent too large"
			}
			k := bi.Int64()
			if k == 0 {
				return big.NewRat(1, 1), ""
			}
			if k < 0 && a.Sign() == 0 {
				return nil, "division by zero"
			}
			ak := k
			if ak < 0 {
				ak = -ak
			}
			e := big.NewInt(ak)
			pn := new(big.Int).Exp(a.Num(), e, nil)
			pd := new(big.Int).Exp(a.Denom(), e, nil)
			if k < 0 {
				pn, pd = pd, pn
			}
			return new(big.Rat).SetFrac(pn, pd), ""
		}
	}
	return nil, "?"
}

func fmtRat(r *big.Rat) string {
	if r.IsInt() {
		return r.Num().String()
	}
	return r.Num().String() + "/" + r.Denom().String()
}

func process(line string) string {
	ts, ok := tokenize(line)
	if !ok {
		return "ERROR syntax"
	}
	p := &parser{ts: ts}
	assign := ""
	if len(ts) >= 2 && ts[0].kind == 'a' && !funcs[ts[0].s] && ts[1].kind == '=' {
		assign = ts[0].s
		p.p = 2
	}
	e := p.expr()
	if p.bad {
		return "ERROR syntax"
	}
	places := -1
	if assign == "" && p.peek() == ':' {
		p.p++
		if p.peek() != 'n' || !p.ts[p.p].isInt {
			return "ERROR syntax"
		}
		v := p.ts[p.p].val.Num()
		if v.Cmp(big.NewInt(100)) > 0 {
			return "ERROR syntax"
		}
		places = int(v.Int64())
		p.p++
	}
	if p.p != len(ts) {
		return "ERROR syntax"
	}
	v, er := eval(e)
	if er != "" {
		return "ERROR " + er
	}
	if assign != "" {
		vars[assign] = v
		return fmtRat(v)
	}
	if places < 0 {
		return fmtRat(v)
	}
	pw := new(big.Int).Exp(ten, big.NewInt(int64(places)), nil)
	sc := new(big.Rat).Mul(v, new(big.Rat).SetInt(pw))
	r := roundRat(sc)
	neg := r.Sign() < 0
	r.Abs(r)
	q, m := new(big.Int).QuoRem(r, pw, new(big.Int))
	s := ""
	if neg {
		s = "-"
	}
	s += q.String()
	if places > 0 {
		ms := m.String()
		for len(ms) < places {
			ms = "0" + ms
		}
		s += "." + ms
	}
	return s
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<24)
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