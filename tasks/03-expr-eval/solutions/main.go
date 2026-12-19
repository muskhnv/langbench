package main

import (
	"bufio"
	"bytes"
	"io"
	"os"
	"strconv"
)

// errSyntax is raised with panic inside the parser and recovered per line.
type errSyntax struct{}

type parser struct {
	s       []byte
	i       int
	divZero bool
}

func (p *parser) skip() {
	for p.i < len(p.s) && (p.s[p.i] == ' ' || p.s[p.i] == '\t') {
		p.i++
	}
}

// peek returns the next non-blank byte, or 0 at end of line.
func (p *parser) peek() byte {
	p.skip()
	if p.i < len(p.s) {
		return p.s[p.i]
	}
	return 0
}

func (p *parser) expr() int64 {
	v := p.term()
	for {
		switch p.peek() {
		case '+':
			p.i++
			v += p.term()
		case '-':
			p.i++
			v -= p.term()
		default:
			return v
		}
	}
}

func (p *parser) term() int64 {
	v := p.unary()
	for {
		op := p.peek()
		if op != '*' && op != '/' && op != '%' {
			return v
		}
		p.i++
		r := p.unary() // always evaluate the right operand: no short-circuit
		switch {
		case op == '*':
			v *= r
		case r == 0:
			p.divZero = true
			v = 0
		case op == '/':
			v /= r // Go truncates toward zero, like C
		default:
			v %= r // sign follows the dividend, like C
		}
	}
}

func (p *parser) unary() int64 {
	neg := false
	for p.peek() == '-' {
		p.i++
		neg = !neg
	}
	v := p.primary()
	if neg {
		v = -v
	}
	return v
}

func (p *parser) primary() int64 {
	c := p.peek()
	switch {
	case c >= '0' && c <= '9':
		var v int64
		for p.i < len(p.s) && p.s[p.i] >= '0' && p.s[p.i] <= '9' {
			v = v*10 + int64(p.s[p.i]-'0')
			p.i++
		}
		return v
	case c == '(':
		p.i++
		v := p.expr()
		if p.peek() != ')' {
			panic(errSyntax{})
		}
		p.i++
		return v
	default:
		panic(errSyntax{})
	}
}

func evaluate(line []byte) (res string) {
	defer func() {
		if r := recover(); r != nil {
			if _, ok := r.(errSyntax); !ok {
				panic(r)
			}
			res = "ERROR syntax"
		}
	}()
	p := parser{s: line}
	v := p.expr()
	if p.peek() != 0 || p.i != len(line) {
		panic(errSyntax{})
	}
	if p.divZero {
		return "ERROR division by zero"
	}
	return strconv.FormatInt(v, 10)
}

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	if len(data) == 0 {
		return // no lines at all
	}
	data = bytes.TrimSuffix(data, []byte{'\n'}) // "\n" alone is one empty line
	for line := range bytes.SplitSeq(data, []byte{'\n'}) {
		out.WriteString(evaluate(line))
		out.WriteByte('\n')
	}
}
