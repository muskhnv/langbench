The program is a recursive-descent parser that follows the grammar directly, using one function per grammar rule.

**Parsing**
- Spaces and tabs are skipped before each token.
- An integer is a maximal run of consecutive digits, so `1 2` is two integers in a row and therefore a syntax error.
- After parsing `expr`, the rest of the line must be only whitespace. Otherwise the line is `ERROR syntax`. Empty and whitespace-only lines fail too, because `primary` finds no token.
- A trailing `\r` is not removed. A carriage return counts as an "other character" and gives `ERROR syntax`.

**Division by zero**
- When `/` or `%` has a zero right operand, a flag is set and the result is taken as 0. Parsing then continues.
- The whole line is always parsed, so syntax errors take priority over division by zero.
- The statement guarantees all intermediate values stay within ±10^18, so 64-bit arithmetic never overflows.

**C semantics**
- Go's `/` truncates toward zero and `%` takes the sign of the dividend, which matches what is required.

**Recursion depth**
- Nesting is at most 1000 parentheses and 1000 unary minus signs in a row. That depth is no problem for Go's growable stacks.

**Input handling**
- Input is read in full and split on `\n`.
- The empty piece after the final newline is ignored.
- A last line without a trailing newline is still evaluated.

```go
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
```