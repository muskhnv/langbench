```go
package main

import (
	"bytes"
	"io"
	"os"
	"sort"
	"unicode/utf8"
)

type synErr struct{ pos int }

type node struct {
	kind int // 0 obj, 1 arr, 2 str, 3 raw (number/literal)
	s    string
	keys []string
	vals []*node
}

type parser struct {
	d        []byte
	n        int
	pos      int
	surr     int
	dupFound bool
	dupKey   string
}

func (p *parser) fail(at int) { panic(synErr{at}) }

func (p *parser) markSurr(sp int) {
	if p.surr < 0 || sp < p.surr {
		p.surr = sp
	}
}

func (p *parser) skipWS() {
	for p.pos < p.n {
		c := p.d[p.pos]
		if c == ' ' || c == '\t' || c == '\n' {
			p.pos++
		} else {
			break
		}
	}
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

func hexVal(c byte) int {
	switch {
	case c >= '0' && c <= '9':
		return int(c - '0')
	case c >= 'a' && c <= 'f':
		return int(c-'a') + 10
	case c >= 'A' && c <= 'F':
		return int(c-'A') + 10
	}
	return -1
}

// u is the index of the 'u' character of a \u escape.
func (p *parser) hex4(u int) int {
	v := 0
	for i := 1; i <= 4; i++ {
		at := u + i
		if at >= p.n {
			p.fail(p.n)
		}
		h := hexVal(p.d[at])
		if h < 0 {
			p.fail(at)
		}
		v = v*16 + h
	}
	return v
}

func (p *parser) parseString() string {
	p.pos++ // opening quote
	var buf []byte
	for {
		if p.pos >= p.n {
			p.fail(p.n)
		}
		c := p.d[p.pos]
		if c == '"' {
			p.pos++
			break
		}
		if c < 0x20 {
			p.fail(p.pos)
		}
		if c != '\\' {
			buf = append(buf, c)
			p.pos++
			continue
		}
		sp := p.pos
		p.pos++
		if p.pos >= p.n {
			p.fail(p.n)
		}
		e := p.d[p.pos]
		switch e {
		case '"', '\\', '/':
			buf = append(buf, e)
			p.pos++
		case 'b':
			buf = append(buf, '\b')
			p.pos++
		case 'f':
			buf = append(buf, '\f')
			p.pos++
		case 'n':
			buf = append(buf, '\n')
			p.pos++
		case 'r':
			buf = append(buf, '\r')
			p.pos++
		case 't':
			buf = append(buf, '\t')
			p.pos++
		case 'u':
			v := p.hex4(p.pos)
			p.pos += 5
			if v >= 0xD800 && v <= 0xDBFF {
				if p.pos+1 < p.n && p.d[p.pos] == '\\' && p.d[p.pos+1] == 'u' {
					lo := p.hex4(p.pos + 1)
					if lo >= 0xDC00 && lo <= 0xDFFF {
						p.pos += 6
						cp := 0x10000 + (v-0xD800)*0x400 + (lo - 0xDC00)
						buf = utf8.AppendRune(buf, rune(cp))
						continue
					}
				}
				p.markSurr(sp)
				buf = utf8.AppendRune(buf, rune(v))
			} else if v >= 0xDC00 && v <= 0xDFFF {
				p.markSurr(sp)
				buf = utf8.AppendRune(buf, rune(v))
			} else {
				buf = utf8.AppendRune(buf, rune(v))
			}
		default:
			p.fail(p.pos)
		}
	}
	return string(buf)
}

func (p *parser) needDigit() {
	if p.pos >= p.n {
		p.fail(p.n)
	}
	if !isDigit(p.d[p.pos]) {
		p.fail(p.pos)
	}
}

func (p *parser) parseNumber() *node {
	start := p.pos
	if p.d[p.pos] == '-' {
		p.pos++
	}
	p.needDigit()
	if p.d[p.pos] == '0' {
		p.pos++
	} else {
		for p.pos < p.n && isDigit(p.d[p.pos]) {
			p.pos++
		}
	}
	if p.pos < p.n && p.d[p.pos] == '.' {
		p.pos++
		p.needDigit()
		for p.pos < p.n && isDigit(p.d[p.pos]) {
			p.pos++
		}
	}
	if p.pos < p.n && (p.d[p.pos] == 'e' || p.d[p.pos] == 'E') {
		p.pos++
		if p.pos < p.n && (p.d[p.pos] == '+' || p.d[p.pos] == '-') {
			p.pos++
		}
		p.needDigit()
		for p.pos < p.n && isDigit(p.d[p.pos]) {
			p.pos++
		}
	}
	return &node{kind: 3, s: string(p.d[start:p.pos])}
}

func (p *parser) lit(w string) *node {
	for i := 0; i < len(w); i++ {
		if p.pos >= p.n {
			p.fail(p.n)
		}
		if p.d[p.pos] != w[i] {
			p.fail(p.pos)
		}
		p.pos++
	}
	return &node{kind: 3, s: w}
}

func (p *parser) parseValue() *node {
	if p.pos >= p.n {
		p.fail(p.n)
	}
	c := p.d[p.pos]
	switch {
	case c == '{':
		return p.parseObject()
	case c == '[':
		return p.parseArray()
	case c == '"':
		return &node{kind: 2, s: p.parseString()}
	case c == '-' || isDigit(c):
		return p.parseNumber()
	case c == 't':
		return p.lit("true")
	case c == 'f':
		return p.lit("false")
	case c == 'n':
		return p.lit("null")
	}
	p.fail(p.pos)
	return nil
}

func (p *parser) parseObject() *node {
	p.pos++
	nd := &node{kind: 0}
	seen := map[string]bool{}
	p.skipWS()
	if p.pos >= p.n {
		p.fail(p.n)
	}
	if p.d[p.pos] == '}' {
		p.pos++
		return nd
	}
	for {
		if p.pos >= p.n {
			p.fail(p.n)
		}
		if p.d[p.pos] != '"' {
			p.fail(p.pos)
		}
		key := p.parseString()
		if seen[key] {
			if !p.dupFound {
				p.dupFound = true
				p.dupKey = key
			}
		}
		seen[key] = true
		p.skipWS()
		if p.pos >= p.n {
			p.fail(p.n)
		}
		if p.d[p.pos] != ':' {
			p.fail(p.pos)
		}
		p.pos++
		p.skipWS()
		val := p.parseValue()
		nd.keys = append(nd.keys, key)
		nd.vals = append(nd.vals, val)
		p.skipWS()
		if p.pos >= p.n {
			p.fail(p.n)
		}
		if p.d[p.pos] == ',' {
			p.pos++
			p.skipWS()
			continue
		}
		if p.d[p.pos] == '}' {
			p.pos++
			return nd
		}
		p.fail(p.pos)
	}
}

func (p *parser) parseArray() *node {
	p.pos++
	nd := &node{kind: 1}
	p.skipWS()
	if p.pos >= p.n {
		p.fail(p.n)
	}
	if p.d[p.pos] == ']' {
		p.pos++
		return nd
	}
	for {
		val := p.parseValue()
		nd.vals = append(nd.vals, val)
		p.skipWS()
		if p.pos >= p.n {
			p.fail(p.n)
		}
		if p.d[p.pos] == ',' {
			p.pos++
			p.skipWS()
			continue
		}
		if p.d[p.pos] == ']' {
			p.pos++
			return nd
		}
		p.fail(p.pos)
	}
}

func parseAll(p *parser) (root *node, errAt int) {
	errAt = -1
	defer func() {
		if r := recover(); r != nil {
			e, ok := r.(synErr)
			if !ok {
				panic(r)
			}
			errAt = e.pos
		}
	}()
	p.skipWS()
	root = p.parseValue()
	p.skipWS()
	if p.pos < p.n {
		p.fail(p.pos)
	}
	return root, -1
}

const hexd = "0123456789abcdef"

func writeStr(buf *bytes.Buffer, s string) {
	buf.WriteByte('"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch c {
		case '"':
			buf.WriteString(`\"`)
		case '\\':
			buf.WriteString(`\\`)
		case '\b':
			buf.WriteString(`\b`)
		case '\f':
			buf.WriteString(`\f`)
		case '\n':
			buf.WriteString(`\n`)
		case '\r':
			buf.WriteString(`\r`)
		case '\t':
			buf.WriteString(`\t`)
		default:
			if c < 0x20 {
				buf.WriteString(`\u00`)
				buf.WriteByte(hexd[c>>4])
				buf.WriteByte(hexd[c&15])
			} else {
				buf.WriteByte(c)
			}
		}
	}
	buf.WriteByte('"')
}

func emit(buf *bytes.Buffer, nd *node) {
	switch nd.kind {
	case 0:
		idx := make([]int, len(nd.keys))
		for i := range idx {
			idx[i] = i
		}
		sort.Slice(idx, func(a, b int) bool {
			return nd.keys[idx[a]] < nd.keys[idx[b]]
		})
		buf.WriteByte('{')
		for j, i := range idx {
			if j > 0 {
				buf.WriteByte(',')
			}
			writeStr(buf, nd.keys[i])
			buf.WriteByte(':')
			emit(buf, nd.vals[i])
		}
		buf.WriteByte('}')
	case 1:
		buf.WriteByte('[')
		for j, v := range nd.vals {
			if j > 0 {
				buf.WriteByte(',')
			}
			emit(buf, v)
		}
		buf.WriteByte(']')
	case 2:
		writeStr(buf, nd.s)
	case 3:
		buf.WriteString(nd.s)
	}
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	p := &parser{d: data, n: len(data), surr: -1}
	root, errAt := parseAll(p)
	var out bytes.Buffer
	if errAt >= 0 {
		out.WriteString("ERROR ")
		out.WriteString(itoa(errAt))
	} else if p.surr >= 0 {
		out.WriteString("SURROGATE ")
		out.WriteString(itoa(p.surr))
	} else if p.dupFound {
		out.WriteString("DUPLICATE ")
		writeStr(&out, p.dupKey)
	} else {
		emit(&out, root)
	}
	out.WriteByte('\n')
	os.Stdout.Write(out.Bytes())
	os.Exit(0)
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	neg := n < 0
	if neg {
		n = -n
	}
	var b []byte
	for n > 0 {
		b = append([]byte{byte('0' + n%10)}, b...)
		n /= 10
	}
	if neg {
		b = append([]byte{'-'}, b...)
	}
	return string(b)
}
```