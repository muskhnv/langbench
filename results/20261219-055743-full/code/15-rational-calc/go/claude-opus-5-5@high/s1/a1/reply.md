Approach:

- **Arithmetic.** All values are `big.Rat`, which always keeps fractions in lowest terms. Its gcd uses Lehmer's algorithm, so reducing 2000-digit fractions costs roughly quadratic time, as the limits require.
- **Syntax check first.** Each line is tokenized, then parsed into a tree. Only a line that parses completely is evaluated, so a syntax error never changes any variable.
- **Evaluation order.** The tree is evaluated depth first, left operand before right, and the first error stops the line. A failed assignment leaves the variable untouched.
- **Powers.** The exponent is checked in the required order: non-integer, then |b| > 1000, then a zero base with a negative exponent. Numerator and denominator are raised separately, so the result stays in lowest terms.
- **`: K` output.** The value is multiplied by 10^K and rounded with exact halves away from zero. The result is then split into an integer part and exactly K fraction digits. A minus sign is printed only if the rounded value is negative.
- **Line endings.** A trailing `\r` is stripped before parsing. The spec only promises `\n`, so this is a defensive choice.

```go
package main

import (
	"bufio"
	"math/big"
	"os"
	"strings"
)

type tok struct {
	kind byte // 'n' number, 'a' name, or operator char
	s    string
}

var funcs = map[string]bool{"floor": true, "ceil": true, "round": true, "abs": true, "num": true, "den": true}

func tokenize(s string) ([]tok, bool) {
	var ts []tok
	i := 0
	n := len(s)
	isD := func(c byte) bool { return c >= '0' && c <= '9' }
	isL := func(c byte) bool { return c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') }
	for i < n {
		c := s[i]
		if c == ' ' || c == '\t' {
			i++
			continue
		}
		if isD(c) {
			j := i
			for j < n && isD(s[j]) {
				j++
			}
			if j+1 < n && s[j] == '.' && isD(s[j+1]) {
				j++
				for j < n && isD(s[j]) {
					j++
				}
			}
			ts = append(ts, tok{'n', s[i:j]})
			i = j
			continue
		}
		if isL(c) {
			j := i
			for j < n && (isL(s[j]) || isD(s[j])) {
				j++
			}
			ts = append(ts, tok{'a', s[i:j]})
			i = j
			continue
		}
		if strings.IndexByte("+-*/^()=:", c) >= 0 {
			ts = append(ts, tok{c, string(c)})
			i++
			continue
		}
		return nil, false
	}
	return ts, true
}

type node struct {
	op   byte // 'n','v','f','u','+','-','*','/','^'
	val  *big.Rat
	name string
	l, r *node
}

type parser struct {
	ts  []tok
	p   int
	bad bool
}

func (ps *parser) peek() byte {
	if ps.p < len(ps.ts) {
		return ps.ts[ps.p].kind
	}
	return 0
}

func (ps *parser) expr() *node {
	l := ps.term()
	for !ps.bad && (ps.peek() == '+' || ps.peek() == '-') {
		op := ps.peek()
		ps.p++
		r := ps.term()
		l = &node{op: op, l: l, r: r}
	}
	return l
}

func (ps *parser) term() *node {
	l := ps.factor()
	for !ps.bad && (ps.peek() == '*' || ps.peek() == '/') {
		op := ps.peek()
		ps.p++
		r := ps.factor()
		l = &node{op: op, l: l, r: r}
	}
	return l
}

func (ps *parser) factor() *node {
	if ps.bad {
		return nil
	}
	if ps.peek() == '-' {
		ps.p++
		x := ps.factor()
		return &node{op: 'u', l: x}
	}
	a := ps.atom()
	if ps.bad {
		return nil
	}
	if ps.peek() == '^' {
		ps.p++
		e := ps.factor()
		return &node{op: '^', l: a, r: e}
	}
	return a
}

func parseNum(s string) *big.Rat {
	dot := strings.IndexByte(s, '.')
	digits := s
	fl := 0
	if dot >= 0 {
		digits = s[:dot] + s[dot+1:]
		fl = len(s) - dot - 1
	}
	a := new(big.Int)
	a.SetString(digits, 10)
	d := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(fl)), nil)
	return new(big.Rat).SetFrac(a, d)
}

func (ps *parser) atom() *node {
	if ps.bad {
		return nil
	}
	if ps.p >= len(ps.ts) {
		ps.bad = true
		return nil
	}
	t := ps.ts[ps.p]
	switch t.kind {
	case 'n':
		ps.p++
		return &node{op: 'n', val: parseNum(t.s)}
	case 'a':
		ps.p++
		if funcs[t.s] {
			if ps.peek() != '(' {
				ps.bad = true
				return nil
			}
			ps.p++
			x := ps.expr()
			if ps.bad || ps.peek() != ')' {
				ps.bad = true
				return nil
			}
			ps.p++
			return &node{op: 'f', name: t.s, l: x}
		}
		return &node{op: 'v', name: t.s}
	case '(':
		ps.p++
		x := ps.expr()
		if ps.bad || ps.peek() != ')' {
			ps.bad = true
			return nil
		}
		ps.p++
		return x
	}
	ps.bad = true
	return nil
}

var vars = map[string]*big.Rat{}

type evalErr struct{ msg string }

func floorRat(a *big.Rat) *big.Int {
	q := new(big.Int)
	m := new(big.Int)
	q.DivMod(a.Num(), a.Denom(), m)
	return q
}

func roundRat(a *big.Rat) *big.Int {
	p := new(big.Int).Abs(a.Num())
	q := a.Denom()
	t := new(big.Int).Lsh(p, 1)
	t.Add(t, q)
	q2 := new(big.Int).Lsh(q, 1)
	t.Quo(t, q2)
	if a.Sign() < 0 {
		t.Neg(t)
	}
	return t
}

func eval(n *node) *big.Rat {
	switch n.op {
	case 'n':
		return n.val
	case 'v':
		v, ok := vars[n.name]
		if !ok {
			panic(evalErr{"undefined variable " + n.name})
		}
		return v
	case 'u':
		x := eval(n.l)
		return new(big.Rat).Neg(x)
	case 'f':
		x := eval(n.l)
		switch n.name {
		case "floor":
			return new(big.Rat).SetInt(floorRat(x))
		case "ceil":
			nx := new(big.Rat).Neg(x)
			f := floorRat(nx)
			f.Neg(f)
			return new(big.Rat).SetInt(f)
		case "round":
			return new(big.Rat).SetInt(roundRat(x))
		case "abs":
			return new(big.Rat).Abs(x)
		case "num":
			return new(big.Rat).SetInt(new(big.Int).Set(x.Num()))
		case "den":
			return new(big.Rat).SetInt(new(big.Int).Set(x.Denom()))
		}
	case '+', '-', '*', '/':
		a := eval(n.l)
		b := eval(n.r)
		r := new(big.Rat)
		switch n.op {
		case '+':
			r.Add(a, b)
		case '-':
			r.Sub(a, b)
		case '*':
			r.Mul(a, b)
		case '/':
			if b.Sign() == 0 {
				panic(evalErr{"division by zero"})
			}
			r.Quo(a, b)
		}
		return r
	case '^':
		a := eval(n.l)
		b := eval(n.r)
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
		p := new(big.Int).Exp(a.Num(), E, nil)
		q := new(big.Int).Exp(a.Denom(), E, nil)
		r := new(big.Rat).SetFrac(p, q)
		if ei < 0 {
			r.Inv(r)
		}
		return r
	}
	return nil
}

func formatPlaces(a *big.Rat, k int) string {
	pw := new(big.Int).Exp(big.NewInt(10), big.NewInt(int64(k)), nil)
	r := new(big.Rat).Mul(a, new(big.Rat).SetInt(pw))
	n := roundRat(r)
	neg := n.Sign() < 0
	n.Abs(n)
	ip := new(big.Int)
	fp := new(big.Int)
	ip.QuoRem(n, pw, fp)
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

func process(line string) (string, bool) {
	if strings.Trim(line, " \t") == "" {
		return "", false
	}
	ts, ok := tokenize(line)
	if !ok || len(ts) == 0 {
		return "ERROR syntax", true
	}
	assign := ""
	start := 0
	if len(ts) >= 2 && ts[0].kind == 'a' && !funcs[ts[0].s] && ts[1].kind == '=' {
		assign = ts[0].s
		start = 2
	}
	ps := &parser{ts: ts, p: start}
	root := ps.expr()
	places := -1
	if !ps.bad && assign == "" && ps.peek() == ':' {
		ps.p++
		if ps.p < len(ts) && ts[ps.p].kind == 'n' && !strings.Contains(ts[ps.p].s, ".") {
			v := new(big.Int)
			v.SetString(ts[ps.p].s, 10)
			if v.Cmp(big.NewInt(100)) <= 0 {
				places = int(v.Int64())
				ps.p++
			} else {
				ps.bad = true
			}
		} else {
			ps.bad = true
		}
	}
	if ps.bad || ps.p != len(ts) {
		return "ERROR syntax", true
	}
	var res *big.Rat
	var errMsg string
	func() {
		defer func() {
			if r := recover(); r != nil {
				if e, ok := r.(evalErr); ok {
					errMsg = e.msg
				} else {
					panic(r)
				}
			}
		}()
		res = eval(root)
	}()
	if errMsg != "" {
		return "ERROR " + errMsg, true
	}
	if assign != "" {
		vars[assign] = res
	}
	if places >= 0 {
		return formatPlaces(res, places), true
	}
	return res.RatString(), true
}

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	for {
		line, err := reader.ReadString('\n')
		if len(line) == 0 && err != nil {
			break
		}
		line = strings.TrimSuffix(line, "\n")
		line = strings.TrimSuffix(line, "\r")
		out, pr := process(line)
		if pr {
			w.WriteString(out)
			w.WriteByte('\n')
		}
		if err != nil {
			break
		}
	}
}
```