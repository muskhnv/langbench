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
	synErr bool
	divErr bool
}

func (p *parser) skip() {
	for p.pos < len(p.s) && (p.s[p.pos] == ' ' || p.s[p.pos] == '\t') {
		p.pos++
	}
}

func (p *parser) peek() byte {
	p.skip()
	if p.pos < len(p.s) {
		return p.s[p.pos]
	}
	return 0
}

func (p *parser) expr() int64 {
	v := p.term()
	if p.synErr {
		return 0
	}
	for {
		c := p.peek()
		if c == '+' || c == '-' {
			p.pos++
			r := p.term()
			if p.synErr {
				return 0
			}
			if c == '+' {
				v += r
			} else {
				v -= r
			}
		} else {
			return v
		}
	}
}

func (p *parser) term() int64 {
	v := p.unary()
	if p.synErr {
		return 0
	}
	for {
		c := p.peek()
		if c == '*' || c == '/' || c == '%' {
			p.pos++
			r := p.unary()
			if p.synErr {
				return 0
			}
			switch c {
			case '*':
				v *= r
			case '/':
				if r == 0 {
					p.divErr = true
					v = 0
				} else {
					v /= r
				}
			case '%':
				if r == 0 {
					p.divErr = true
					v = 0
				} else {
					v %= r
				}
			}
		} else {
			return v
		}
	}
}

func (p *parser) unary() int64 {
	c := p.peek()
	if c == '-' {
		p.pos++
		v := p.unary()
		return -v
	}
	return p.primary()
}

func (p *parser) primary() int64 {
	c := p.peek()
	if c == '(' {
		p.pos++
		v := p.expr()
		if p.synErr {
			return 0
		}
		if p.peek() != ')' {
			p.synErr = true
			return 0
		}
		p.pos++
		return v
	}
	if c >= '0' && c <= '9' {
		var v int64
		for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
			v = v*10 + int64(p.s[p.pos]-'0')
			p.pos++
		}
		return v
	}
	p.synErr = true
	return 0
}

func eval(line []byte) string {
	p := &parser{s: line}
	v := p.expr()
	if !p.synErr {
		p.skip()
		if p.pos != len(p.s) {
			p.synErr = true
		}
	}
	if p.synErr {
		return "ERROR syntax"
	}
	if p.divErr {
		return "ERROR division by zero"
	}
	return strconv.FormatInt(v, 10)
}

func main() {
	r := bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	for {
		line, err := r.ReadBytes('\n')
		if len(line) > 0 {
			if line[len(line)-1] == '\n' {
				line = line[:len(line)-1]
			}
			w.WriteString(eval(line))
			w.WriteByte('\n')
		}
		if err != nil {
			if err == io.EOF {
				break
			}
			break
		}
	}
}
