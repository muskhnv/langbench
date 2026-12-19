```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strconv"
)

type parser struct {
	s    []byte
	pos  int
	err  bool
	divz bool
}

func (p *parser) skip() {
	for p.pos < len(p.s) && (p.s[p.pos] == ' ' || p.s[p.pos] == '\t') {
		p.pos++
	}
}

func (p *parser) peek() byte {
	if p.pos < len(p.s) {
		return p.s[p.pos]
	}
	return 0
}

func (p *parser) parseExpr() int64 {
	v := p.parseTerm()
	for !p.err {
		p.skip()
		c := p.peek()
		if c != '+' && c != '-' {
			break
		}
		p.pos++
		r := p.parseTerm()
		if p.err {
			return 0
		}
		if c == '+' {
			v = v + r
		} else {
			v = v - r
		}
	}
	return v
}

func (p *parser) parseTerm() int64 {
	v := p.parseUnary()
	for !p.err {
		p.skip()
		c := p.peek()
		if c != '*' && c != '/' && c != '%' {
			break
		}
		p.pos++
		r := p.parseUnary()
		if p.err {
			return 0
		}
		switch c {
		case '*':
			v = v * r
		case '/':
			if r == 0 {
				p.divz = true
				v = 0
			} else {
				v = v / r
			}
		case '%':
			if r == 0 {
				p.divz = true
				v = 0
			} else {
				v = v % r
			}
		}
	}
	return v
}

func (p *parser) parseUnary() int64 {
	p.skip()
	if p.peek() == '-' {
		p.pos++
		v := p.parseUnary()
		return -v
	}
	return p.parsePrimary()
}

func (p *parser) parsePrimary() int64 {
	p.skip()
	c := p.peek()
	if c >= '0' && c <= '9' {
		var v int64
		for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
			v = v*10 + int64(p.s[p.pos]-'0')
			p.pos++
		}
		return v
	}
	if c == '(' {
		p.pos++
		v := p.parseExpr()
		if p.err {
			return 0
		}
		p.skip()
		if p.peek() != ')' {
			p.err = true
			return 0
		}
		p.pos++
		return v
	}
	p.err = true
	return 0
}

func evalLine(line []byte) string {
	p := &parser{s: line}
	v := p.parseExpr()
	if !p.err {
		p.skip()
		if p.pos != len(p.s) {
			p.err = true
		}
	}
	if p.err {
		return "ERROR syntax"
	}
	if p.divz {
		return "ERROR division by zero"
	}
	return strconv.FormatInt(v, 10)
}

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<16)
	writer := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer writer.Flush()

	for {
		line, err := reader.ReadString('\n')
		if len(line) > 0 {
			// strip the trailing newline only
			b := []byte(line)
			if len(b) > 0 && b[len(b)-1] == '\n' {
				b = b[:len(b)-1]
			}
			fmt.Fprintln(writer, evalLine(b))
		}
		if err != nil {
			if err != io.EOF {
				// unexpected read error; just stop
			}
			break
		}
	}
}
```