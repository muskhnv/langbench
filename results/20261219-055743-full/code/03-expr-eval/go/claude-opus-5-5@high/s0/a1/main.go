package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

type parser struct {
	s      []byte
	pos    int
	bad    bool
	divz   bool
}

func (p *parser) ws() {
	for p.pos < len(p.s) && (p.s[p.pos] == ' ' || p.s[p.pos] == '\t') {
		p.pos++
	}
}

func (p *parser) peek() byte {
	p.ws()
	if p.pos < len(p.s) {
		return p.s[p.pos]
	}
	return 0
}

func (p *parser) expr() int64 {
	v := p.term()
	for !p.bad {
		c := p.peek()
		if c == '+' || c == '-' {
			p.pos++
			r := p.term()
			if p.bad {
				return 0
			}
			if c == '+' {
				v += r
			} else {
				v -= r
			}
		} else {
			break
		}
	}
	return v
}

func (p *parser) term() int64 {
	v := p.unary()
	for !p.bad {
		c := p.peek()
		if c == '*' || c == '/' || c == '%' {
			p.pos++
			r := p.unary()
			if p.bad {
				return 0
			}
			switch c {
			case '*':
				v *= r
			case '/':
				if r == 0 {
					p.divz = true
					v = 0
				} else {
					v /= r
				}
			case '%':
				if r == 0 {
					p.divz = true
					v = 0
				} else {
					v %= r
				}
			}
		} else {
			break
		}
	}
	return v
}

func (p *parser) unary() int64 {
	if p.bad {
		return 0
	}
	c := p.peek()
	if c == '-' {
		p.pos++
		return -p.unary()
	}
	return p.primary()
}

func (p *parser) primary() int64 {
	if p.bad {
		return 0
	}
	c := p.peek()
	if c == '(' {
		p.pos++
		v := p.expr()
		if p.bad {
			return 0
		}
		if p.peek() != ')' {
			p.bad = true
			return 0
		}
		p.pos++
		return v
	}
	if c >= '0' && c <= '9' {
		var v int64
		for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
			v = v*10 + int64(p.s[p.pos]-'0')
			if v > 4e18 {
				v = 4e18
			}
			p.pos++
		}
		return v
	}
	p.bad = true
	return 0
}

func main() {
	data, _ := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<20))
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	start := 0
	process := func(line []byte) {
		p := &parser{s: line}
		v := p.expr()
		if !p.bad {
			p.ws()
			if p.pos != len(p.s) {
				p.bad = true
			}
		}
		if p.bad {
			w.WriteString("ERROR syntax\n")
		} else if p.divz {
			w.WriteString("ERROR division by zero\n")
		} else {
			w.WriteString(strconv.FormatInt(v, 10))
			w.WriteByte('\n')
		}
	}
	for i := 0; i < len(data); i++ {
		if data[i] == '\n' {
			process(data[start:i])
			start = i + 1
		}
	}
	if start < len(data) {
		process(data[start:])
	}
}
