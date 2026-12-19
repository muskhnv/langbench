```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

type parser struct {
	s       []byte
	pos     int
	divZero bool
}

func (p *parser) skip() {
	for p.pos < len(p.s) && (p.s[p.pos] == ' ' || p.s[p.pos] == '\t') {
		p.pos++
	}
}

func (p *parser) parseExpr() (int64, bool) {
	v, ok := p.parseTerm()
	if !ok {
		return 0, false
	}
	for {
		p.skip()
		if p.pos >= len(p.s) {
			break
		}
		c := p.s[p.pos]
		if c != '+' && c != '-' {
			break
		}
		p.pos++
		r, ok := p.parseTerm()
		if !ok {
			return 0, false
		}
		if c == '+' {
			v += r
		} else {
			v -= r
		}
	}
	return v, true
}

func (p *parser) parseTerm() (int64, bool) {
	v, ok := p.parseUnary()
	if !ok {
		return 0, false
	}
	for {
		p.skip()
		if p.pos >= len(p.s) {
			break
		}
		c := p.s[p.pos]
		if c != '*' && c != '/' && c != '%' {
			break
		}
		p.pos++
		r, ok := p.parseUnary()
		if !ok {
			return 0, false
		}
		switch c {
		case '*':
			v *= r
		case '/':
			if r == 0 {
				p.divZero = true
				v = 0
			} else if r == -1 {
				v = -v
			} else {
				v /= r
			}
		case '%':
			if r == 0 {
				p.divZero = true
				v = 0
			} else if r == -1 {
				v = 0
			} else {
				v %= r
			}
		}
	}
	return v, true
}

func (p *parser) parseUnary() (int64, bool) {
	p.skip()
	if p.pos < len(p.s) && p.s[p.pos] == '-' {
		p.pos++
		v, ok := p.parseUnary()
		if !ok {
			return 0, false
		}
		return -v, true
	}
	return p.parsePrimary()
}

func (p *parser) parsePrimary() (int64, bool) {
	p.skip()
	if p.pos >= len(p.s) {
		return 0, false
	}
	c := p.s[p.pos]
	if c >= '0' && c <= '9' {
		var v int64
		for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
			v = v*10 + int64(p.s[p.pos]-'0')
			p.pos++
		}
		return v, true
	}
	if c == '(' {
		p.pos++
		v, ok := p.parseExpr()
		if !ok {
			return 0, false
		}
		p.skip()
		if p.pos >= len(p.s) || p.s[p.pos] != ')' {
			return 0, false
		}
		p.pos++
		return v, true
	}
	return 0, false
}

func evalLine(line []byte) string {
	p := &parser{s: line}
	v, ok := p.parseExpr()
	if ok {
		p.skip()
		if p.pos != len(p.s) {
			ok = false
		}
	}
	if !ok {
		return "ERROR syntax"
	}
	if p.divZero {
		return "ERROR division by zero"
	}
	return strconv.FormatInt(v, 10)
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	start := 0
	for start < len(data) {
		idx := -1
		for i := start; i < len(data); i++ {
			if data[i] == '\n' {
				idx = i
				break
			}
		}
		var line []byte
		if idx < 0 {
			line = data[start:]
			start = len(data)
		} else {
			line = data[start:idx]
			start = idx + 1
		}
		w.WriteString(evalLine(line))
		w.WriteByte('\n')
	}
}
```