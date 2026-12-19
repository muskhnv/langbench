The program reads each line and evaluates it with a recursive-descent parser that follows the grammar directly.

- **Errors:** A syntax error stops parsing immediately. A division by zero only sets a flag and yields 0, so the rest of the line is still checked for syntax. After the parse, a syntax error is reported first, then a division by zero, otherwise the value.
- **Whitespace:** Only spaces and tabs are skipped. Any other character, including `\r`, is a syntax error. A final line without a trailing `\n` is still processed.
- **Range:** Literals are at most 10^18 and every intermediate value stays within ±10^18, so plain `int64` arithmetic never overflows, even with long runs of leading zeros. Go's `/` and `%` already truncate toward zero with the dividend's sign, as required.
- **Recursion depth:** At most about 2000 levels (1000 parentheses plus 1000 unary minus signs), which Go's growable stacks handle without trouble.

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
	i      int
	bad    bool
	divz   bool
}

func (p *parser) skip() {
	for p.i < len(p.s) && (p.s[p.i] == ' ' || p.s[p.i] == '\t') {
		p.i++
	}
}

func (p *parser) peek() byte {
	p.skip()
	if p.i < len(p.s) {
		return p.s[p.i]
	}
	return 0
}

func (p *parser) expr() int64 {
	v := p.term()
	if p.bad {
		return 0
	}
	for {
		c := p.peek()
		if c == '+' || c == '-' {
			p.i++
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
			return v
		}
	}
}

func (p *parser) term() int64 {
	v := p.unary()
	if p.bad {
		return 0
	}
	for {
		c := p.peek()
		if c == '*' || c == '/' || c == '%' {
			p.i++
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
			return v
		}
	}
}

func (p *parser) unary() int64 {
	c := p.peek()
	if c == '-' {
		p.i++
		v := p.unary()
		return -v
	}
	return p.primary()
}

func (p *parser) primary() int64 {
	c := p.peek()
	if c == '(' {
		p.i++
		v := p.expr()
		if p.bad {
			return 0
		}
		if p.peek() != ')' {
			p.bad = true
			return 0
		}
		p.i++
		return v
	}
	if c >= '0' && c <= '9' {
		var v int64
		for p.i < len(p.s) && p.s[p.i] >= '0' && p.s[p.i] <= '9' {
			v = v*10 + int64(p.s[p.i]-'0')
			p.i++
		}
		return v
	}
	p.bad = true
	return 0
}

func main() {
	r := bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	for {
		line, err := r.ReadBytes('\n')
		if len(line) == 0 && err != nil {
			break
		}
		if len(line) > 0 && line[len(line)-1] == '\n' {
			line = line[:len(line)-1]
		}
		p := &parser{s: line}
		v := p.expr()
		if !p.bad {
			p.skip()
			if p.i != len(p.s) {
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
		if err == io.EOF {
			break
		}
	}
}
```