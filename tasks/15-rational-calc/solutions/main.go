// Exact rational calculator on math/big (big.Rat keeps values in lowest terms).
package main

import (
	"bufio"
	"errors"
	"io"
	"math/big"
	"os"
	"strings"
)

var (
	errSyntax     = errors.New("syntax")
	errDivZero    = errors.New("division by zero")
	errNonInteger = errors.New("non-integer exponent")
	errTooLarge   = errors.New("exponent too large")
	bigTwo        = big.NewInt(2)
	maxExponent   = big.NewInt(1000)
	ten           = big.NewInt(10)
	functionNames = map[string]bool{
		"floor": true, "ceil": true, "round": true, "abs": true, "num": true, "den": true,
	}
	operatorTokens = "+-*/^()=:"
)

// ---------------------------------------------------------------- tokens

type tokKind int

const (
	tNum tokKind = iota
	tName
	tOp
	tEnd
)

type token struct {
	kind tokKind
	text string // NUMBER or NAME text, or the operator character
}

func isDigit(c byte) bool     { return c >= '0' && c <= '9' }
func isNameStart(c byte) bool { return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c == '_' }

// lex splits a line into tokens followed by a tEnd marker.
func lex(s string) ([]token, error) {
	var toks []token
	for i := 0; i < len(s); {
		c := s[i]
		j := i + 1
		var kind tokKind
		switch {
		case c == ' ' || c == '\t':
			i++
			continue
		case isDigit(c):
			kind = tNum
			for j < len(s) && isDigit(s[j]) {
				j++
			}
			if j+1 < len(s) && s[j] == '.' && isDigit(s[j+1]) {
				j += 2
				for j < len(s) && isDigit(s[j]) {
					j++
				}
			}
		case isNameStart(c):
			kind = tName
			for j < len(s) && (isNameStart(s[j]) || isDigit(s[j])) {
				j++
			}
		case strings.IndexByte(operatorTokens, c) >= 0:
			kind = tOp
		default:
			return nil, errSyntax
		}
		toks = append(toks, token{kind, s[i:j]})
		i = j
	}
	return append(toks, token{kind: tEnd}), nil
}

// ---------------------------------------------------------------- syntax tree

type node any

type (
	numNode struct{ val *big.Rat }
	varNode struct{ name string }
	negNode struct{ arg node }
	binNode struct {
		op          byte
		left, right node
	}
	funcNode struct {
		name string
		arg  node
	}
)

type parser struct {
	toks []token
	pos  int
}

func (p *parser) isOp(op byte) bool {
	t := p.toks[p.pos]
	return t.kind == tOp && t.text[0] == op
}

func (p *parser) expect(op byte) error {
	if !p.isOp(op) {
		return errSyntax
	}
	p.pos++
	return nil
}

func (p *parser) expr() (node, error) {
	left, err := p.term()
	for err == nil && (p.isOp('+') || p.isOp('-')) {
		op := p.toks[p.pos].text[0]
		p.pos++
		var right node
		if right, err = p.term(); err == nil {
			left = binNode{op, left, right}
		}
	}
	return left, err
}

func (p *parser) term() (node, error) {
	left, err := p.factor()
	for err == nil && (p.isOp('*') || p.isOp('/')) {
		op := p.toks[p.pos].text[0]
		p.pos++
		var right node
		if right, err = p.factor(); err == nil {
			left = binNode{op, left, right}
		}
	}
	return left, err
}

func (p *parser) factor() (node, error) {
	if p.isOp('-') {
		p.pos++
		arg, err := p.factor()
		return negNode{arg}, err
	}
	return p.power()
}

func (p *parser) power() (node, error) {
	base, err := p.atom()
	if err != nil || !p.isOp('^') {
		return base, err
	}
	p.pos++
	exp, err := p.factor()
	return binNode{'^', base, exp}, err
}

func (p *parser) atom() (node, error) {
	t := p.toks[p.pos]
	switch {
	case t.kind == tNum:
		p.pos++
		return numNode{literal(t.text)}, nil
	case t.kind == tName && !functionNames[t.text]:
		p.pos++
		return varNode{t.text}, nil
	case t.kind == tName:
		p.pos++
		if err := p.expect('('); err != nil {
			return nil, err
		}
		arg, err := p.expr()
		if err == nil {
			err = p.expect(')')
		}
		return funcNode{t.text, arg}, err
	case p.isOp('('):
		p.pos++
		e, err := p.expr()
		if err == nil {
			err = p.expect(')')
		}
		return e, err
	}
	return nil, errSyntax
}

// literal converts a NUMBER token such as "007.50" to an exact value.
func literal(text string) *big.Rat {
	whole, frac, _ := strings.Cut(text, ".")
	num, _ := new(big.Int).SetString(whole+frac, 10)
	den := new(big.Int).Exp(ten, big.NewInt(int64(len(frac))), nil)
	return new(big.Rat).SetFrac(num, den)
}

// ---------------------------------------------------------------- evaluation

type undefinedError struct{ name string }

func (e undefinedError) Error() string { return "undefined variable " + e.name }

// floorInt returns floor(a); big.Int.Div is Euclidean, which is floor for a positive divisor.
func floorInt(a *big.Rat) *big.Int {
	return new(big.Int).Div(a.Num(), a.Denom())
}

// roundInt returns the nearest integer to a, halves away from zero.
func roundInt(a *big.Rat) *big.Int {
	n := new(big.Int).Abs(a.Num())
	n.Mul(n, bigTwo).Add(n, a.Denom())
	n.Quo(n, new(big.Int).Mul(a.Denom(), bigTwo))
	if a.Sign() < 0 {
		n.Neg(n)
	}
	return n
}

func power(a, b *big.Rat) (*big.Rat, error) {
	if !b.IsInt() {
		return nil, errNonInteger
	}
	e := b.Num()
	if new(big.Int).Abs(e).Cmp(maxExponent) > 0 {
		return nil, errTooLarge
	}
	if e.Sign() < 0 {
		if a.Sign() == 0 {
			return nil, errDivZero
		}
		a = new(big.Rat).Inv(a)
	}
	n := new(big.Int).Abs(e)
	num := new(big.Int).Exp(a.Num(), n, nil)
	den := new(big.Int).Exp(a.Denom(), n, nil)
	return new(big.Rat).SetFrac(num, den), nil
}

type calc struct {
	vars map[string]*big.Rat
}

// eval evaluates left to right, depth first. Values are never mutated after
// creation, so variables can share them.
func (c *calc) eval(n node) (*big.Rat, error) {
	switch n := n.(type) {
	case numNode:
		return n.val, nil
	case varNode:
		v, ok := c.vars[n.name]
		if !ok {
			return nil, undefinedError{n.name}
		}
		return v, nil
	case negNode:
		v, err := c.eval(n.arg)
		if err != nil {
			return nil, err
		}
		return new(big.Rat).Neg(v), nil
	case funcNode:
		v, err := c.eval(n.arg)
		if err != nil {
			return nil, err
		}
		switch n.name {
		case "floor":
			return new(big.Rat).SetInt(floorInt(v)), nil
		case "ceil":
			f := floorInt(new(big.Rat).Neg(v))
			return new(big.Rat).SetInt(f.Neg(f)), nil
		case "round":
			return new(big.Rat).SetInt(roundInt(v)), nil
		case "abs":
			return new(big.Rat).Abs(v), nil
		case "num":
			return new(big.Rat).SetInt(v.Num()), nil
		default: // den
			return new(big.Rat).SetInt(v.Denom()), nil
		}
	}
	b := n.(binNode)
	left, err := c.eval(b.left)
	if err != nil {
		return nil, err
	}
	right, err := c.eval(b.right)
	if err != nil {
		return nil, err
	}
	switch b.op {
	case '+':
		return new(big.Rat).Add(left, right), nil
	case '-':
		return new(big.Rat).Sub(left, right), nil
	case '*':
		return new(big.Rat).Mul(left, right), nil
	case '/':
		if right.Sign() == 0 {
			return nil, errDivZero
		}
		return new(big.Rat).Quo(left, right), nil
	}
	return power(left, right)
}

// formatPlaces prints a rounded to k decimal places, halves away from zero.
func formatPlaces(a *big.Rat, k int) string {
	scale := new(big.Int).Exp(ten, big.NewInt(int64(k)), nil)
	n := roundInt(new(big.Rat).Mul(a, new(big.Rat).SetInt(scale)))
	digits := new(big.Int).Abs(n).String()
	sign := ""
	if n.Sign() < 0 {
		sign = "-"
	}
	if k == 0 {
		return sign + digits
	}
	if len(digits) < k+1 {
		digits = strings.Repeat("0", k+1-len(digits)) + digits
	}
	return sign + digits[:len(digits)-k] + "." + digits[len(digits)-k:]
}

// parsePlaces reads PLACES: a NUMBER without '.' whose value is at most 100.
func parsePlaces(t token) (int, error) {
	if t.kind != tNum || strings.Contains(t.text, ".") {
		return 0, errSyntax
	}
	digits := strings.TrimLeft(t.text, "0")
	if len(digits) > 3 {
		return 0, errSyntax
	}
	v := 0
	for i := 0; i < len(digits); i++ {
		v = v*10 + int(digits[i]-'0')
	}
	if v > 100 {
		return 0, errSyntax
	}
	return v, nil
}

// parseStatement returns the assignment target ("" if none), the expression
// and the number of places (-1 if none).
func parseStatement(toks []token) (string, node, int, error) {
	p := &parser{toks: toks}
	target, places := "", -1
	isVar := toks[0].kind == tName && !functionNames[toks[0].text]
	if isVar && toks[1].kind == tOp && toks[1].text == "=" {
		target = toks[0].text
		p.pos = 2
	}
	tree, err := p.expr()
	if err != nil {
		return "", nil, 0, err
	}
	if target == "" && p.isOp(':') {
		if places, err = parsePlaces(toks[p.pos+1]); err != nil {
			return "", nil, 0, err
		}
		p.pos += 2
	}
	if toks[p.pos].kind != tEnd {
		return "", nil, 0, errSyntax
	}
	return target, tree, places, nil
}

// runLine returns the output line, or false for a blank line.
func (c *calc) runLine(line string) (string, bool) {
	toks, err := lex(line)
	if err != nil {
		return "ERROR syntax", true
	}
	if len(toks) == 1 {
		return "", false
	}
	target, tree, places, err := parseStatement(toks)
	if err != nil {
		return "ERROR syntax", true
	}
	v, err := c.eval(tree)
	if err != nil {
		return "ERROR " + err.Error(), true
	}
	if target != "" {
		c.vars[target] = v
	}
	if places >= 0 {
		return formatPlaces(v, places), true
	}
	return v.RatString(), true
}

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()

	c := &calc{vars: map[string]*big.Rat{}}
	text := strings.TrimSuffix(string(data), "\n")
	for _, line := range strings.Split(text, "\n") {
		if res, ok := c.runLine(line); ok {
			out.WriteString(res)
			out.WriteByte('\n')
		}
	}
}
