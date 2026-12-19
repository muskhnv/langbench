```go
package main

import (
	"bufio"
	"os"
	"strconv"
	"strings"
)

type parseErr struct{}

type parser struct {
	s    string
	p    int
	divz bool
}

func (ps *parser) ws() {
	for ps.p < len(ps.s) && (ps.s[ps.p] == ' ' || ps.s[ps.p] == '\t') {
		ps.p++
	}
}

func (ps *parser) expr() int64 {
	v := ps.term()
	for {
		ps.ws()
		if ps.p >= len(ps.s) {
			return v
		}
		c := ps.s[ps.p]
		if c == '+' {
			ps.p++
			v += ps.term()
		} else if c == '-' {
			ps.p++
			v -= ps.term()
		} else {
			return v
		}
	}
}

func (ps *parser) term() int64 {
	v := ps.unary()
	for {
		ps.ws()
		if ps.p >= len(ps.s) {
			return v
		}
		c := ps.s[ps.p]
		switch c {
		case '*':
			ps.p++
			r := ps.unary()
			v *= r
		case '/':
			ps.p++
			r := ps.unary()
			if r == 0 {
				ps.divz = true
				v = 0
			} else {
				v /= r
			}
		case '%':
			ps.p++
			r := ps.unary()
			if r == 0 {
				ps.divz = true
				v = 0
			} else {
				v %= r
			}
		default:
			return v
		}
	}
}

func (ps *parser) unary() int64 {
	ps.ws()
	if ps.p < len(ps.s) && ps.s[ps.p] == '-' {
		ps.p++
		return -ps.unary()
	}
	return ps.primary()
}

func (ps *parser) primary() int64 {
	ps.ws()
	if ps.p < len(ps.s) && ps.s[ps.p] >= '0' && ps.s[ps.p] <= '9' {
		var v int64
		for ps.p < len(ps.s) && ps.s[ps.p] >= '0' && ps.s[ps.p] <= '9' {
			v = v*10 + int64(ps.s[ps.p]-'0')
			ps.p++
		}
		return v
	}
	if ps.p < len(ps.s) && ps.s[ps.p] == '(' {
		ps.p++
		v := ps.expr()
		ps.ws()
		if ps.p < len(ps.s) && ps.s[ps.p] == ')' {
			ps.p++
			return v
		}
		panic(parseErr{})
	}
	panic(parseErr{})
}

func eval(line string) (out string) {
	defer func() {
		if r := recover(); r != nil {
			out = "ERROR syntax"
		}
	}()
	ps := &parser{s: line}
	v := ps.expr()
	ps.ws()
	if ps.p != len(ps.s) {
		panic(parseErr{})
	}
	if ps.divz {
		return "ERROR division by zero"
	}
	return strconv.FormatInt(v, 10)
}

func main() {
	rd := bufio.NewReaderSize(os.Stdin, 1<<16)
	wr := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer wr.Flush()
	for {
		line, err := rd.ReadString('\n')
		if err != nil && len(line) == 0 {
			break
		}
		line = strings.TrimSuffix(line, "\n")
		wr.WriteString(eval(line))
		wr.WriteString("\n")
		if err != nil {
			break
		}
	}
}
```