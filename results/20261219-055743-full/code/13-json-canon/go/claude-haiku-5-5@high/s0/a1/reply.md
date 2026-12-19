## Approach

The program makes one recursive-descent pass over the input, with a few extra checks along the way.

- **Syntax.** Each token is checked byte by byte. The parser fails at the first byte that cannot continue a valid JSON text, or at the input length if the input ends early. This gives the required prefix-based error offset. Failures are signalled with a panic that is recovered in `main`.
- **Surrogates.** While decoding each string, a high surrogate escape is paired only with an immediately following low surrogate escape. Any other surrogate escape is recorded, and the smallest recorded backslash offset is kept.
- **Duplicates.** Each object gets a map of decoded keys. The smallest starting offset of a repeated key across all objects is kept.
- **Output.** The check order is syntax, then surrogates, then duplicates. Only if all pass is the tree written out. Object members are sorted by decoded key (byte order on valid UTF-8 equals code point order), numbers are copied raw, and strings use the required escapes with lowercase `\u00xx`.

I have not compiled or run this code; the reasoning above was checked by hand against the examples.

```go
package main

import (
	"bytes"
	"io"
	"os"
	"sort"
	"strconv"
	"unicode/utf8"
)

type synErr struct{ pos int }

type node struct {
	kind byte // 'o' object, 'a' array, 's' string, 'n' number, 'l' literal
	str  string
	keys []string
	vals []*node
}

var (
	data     []byte
	n, pos   int
	surPos   = -1
	dupFound bool
	dupPos   = -1
	dupKey   string
)

func fail(p int) {
	panic(synErr{p})
}

func skipWS() {
	for pos < n {
		c := data[pos]
		if c == ' ' || c == '\t' || c == '\n' {
			pos++
		} else {
			break
		}
	}
}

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

func expectLit(w string) {
	for i := 0; i < len(w); i++ {
		if pos >= n {
			fail(n)
		}
		if data[pos] != w[i] {
			fail(pos)
		}
		pos++
	}
}

func isDigit(c byte) bool {
	return c >= '0' && c <= '9'
}

func parseNumber() *node {
	start := pos
	if data[pos] == '-' {
		pos++
	}
	if pos >= n {
		fail(n)
	}
	if !isDigit(data[pos]) {
		fail(pos)
	}
	if data[pos] == '0' {
		pos++
	} else {
		for pos < n && isDigit(data[pos]) {
			pos++
		}
	}
	if pos < n && data[pos] == '.' {
		pos++
		if pos >= n {
			fail(n)
		}
		if !isDigit(data[pos]) {
			fail(pos)
		}
		for pos < n && isDigit(data[pos]) {
			pos++
		}
	}
	if pos < n && (data[pos] == 'e' || data[pos] == 'E') {
		pos++
		if pos < n && (data[pos] == '+' || data[pos] == '-') {
			pos++
		}
		if pos >= n {
			fail(n)
		}
		if !isDigit(data[pos]) {
			fail(pos)
		}
		for pos < n && isDigit(data[pos]) {
			pos++
		}
	}
	return &node{kind: 'n', str: string(data[start:pos])}
}

// peekLow checks whether at position p there is a \uXXXX escape with a low surrogate value.
func peekLow(p int) (int, bool) {
	if p+6 > n {
		return 0, false
	}
	if data[p] != '\\' || data[p+1] != 'u' {
		return 0, false
	}
	v := 0
	for k := 2; k < 6; k++ {
		h := hexVal(data[p+k])
		if h < 0 {
			return 0, false
		}
		v = v*16 + h
	}
	if v >= 0xDC00 && v <= 0xDFFF {
		return v, true
	}
	return 0, false
}

func recordSur(p int) {
	if surPos < 0 || p < surPos {
		surPos = p
	}
}

func parseString() string {
	pos++ // opening quote
	var b []byte
	for {
		if pos >= n {
			fail(n)
		}
		c := data[pos]
		if c == '"' {
			pos++
			return string(b)
		}
		if c == '\\' {
			esc := pos
			pos++
			if pos >= n {
				fail(n)
			}
			switch data[pos] {
			case '"':
				b = append(b, '"')
				pos++
			case '\\':
				b = append(b, '\\')
				pos++
			case '/':
				b = append(b, '/')
				pos++
			case 'b':
				b = append(b, 8)
				pos++
			case 'f':
				b = append(b, 12)
				pos++
			case 'n':
				b = append(b, 10)
				pos++
			case 'r':
				b = append(b, 13)
				pos++
			case 't':
				b = append(b, 9)
				pos++
			case 'u':
				pos++
				v := 0
				for k := 0; k < 4; k++ {
					if pos >= n {
						fail(n)
					}
					h := hexVal(data[pos])
					if h < 0 {
						fail(pos)
					}
					v = v*16 + h
					pos++
				}
				if v >= 0xD800 && v <= 0xDBFF {
					if lo, ok := peekLow(pos); ok {
						pos += 6
						r := 0x10000 + (v-0xD800)<<10 + (lo - 0xDC00)
						b = utf8.AppendRune(b, rune(r))
						continue
					}
					recordSur(esc)
					b = utf8.AppendRune(b, 0xFFFD)
				} else if v >= 0xDC00 && v <= 0xDFFF {
					recordSur(esc)
					b = utf8.AppendRune(b, 0xFFFD)
				} else {
					b = utf8.AppendRune(b, rune(v))
				}
			default:
				fail(pos)
			}
			continue
		}
		if c < 0x20 {
			fail(pos)
		}
		b = append(b, c)
		pos++
	}
}

func parseValue() *node {
	if pos >= n {
		fail(n)
	}
	c := data[pos]
	switch {
	case c == '{':
		return parseObject()
	case c == '[':
		return parseArray()
	case c == '"':
		return &node{kind: 's', str: parseString()}
	case c == '-' || isDigit(c):
		return parseNumber()
	case c == 't':
		expectLit("true")
		return &node{kind: 'l', str: "true"}
	case c == 'f':
		expectLit("false")
		return &node{kind: 'l', str: "false"}
	case c == 'n':
		expectLit("null")
		return &node{kind: 'l', str: "null"}
	}
	fail(pos)
	return nil
}

func parseObject() *node {
	pos++ // '{'
	nd := &node{kind: 'o'}
	skipWS()
	if pos >= n {
		fail(n)
	}
	if data[pos] == '}' {
		pos++
		return nd
	}
	seen := map[string]bool{}
	for {
		if pos >= n {
			fail(n)
		}
		if data[pos] != '"' {
			fail(pos)
		}
		keyStart := pos
		key := parseString()
		skipWS()
		if pos >= n {
			fail(n)
		}
		if data[pos] != ':' {
			fail(pos)
		}
		pos++
		skipWS()
		val := parseValue()
		if seen[key] {
			if !dupFound || keyStart < dupPos {
				dupFound = true
				dupPos = keyStart
				dupKey = key
			}
		} else {
			seen[key] = true
		}
		nd.keys = append(nd.keys, key)
		nd.vals = append(nd.vals, val)
		skipWS()
		if pos >= n {
			fail(n)
		}
		if data[pos] == ',' {
			pos++
			skipWS()
			continue
		}
		if data[pos] == '}' {
			pos++
			return nd
		}
		fail(pos)
	}
}

func parseArray() *node {
	pos++ // '['
	nd := &node{kind: 'a'}
	skipWS()
	if pos >= n {
		fail(n)
	}
	if data[pos] == ']' {
		pos++
		return nd
	}
	for {
		val := parseValue()
		nd.vals = append(nd.vals, val)
		skipWS()
		if pos >= n {
			fail(n)
		}
		if data[pos] == ',' {
			pos++
			skipWS()
			continue
		}
		if data[pos] == ']' {
			pos++
			return nd
		}
		fail(pos)
	}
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
		case 8:
			buf.WriteString(`\b`)
		case 12:
			buf.WriteString(`\f`)
		case 10:
			buf.WriteString(`\n`)
		case 13:
			buf.WriteString(`\r`)
		case 9:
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

func write(buf *bytes.Buffer, nd *node) {
	switch nd.kind {
	case 'o':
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
			write(buf, nd.vals[i])
		}
		buf.WriteByte('}')
	case 'a':
		buf.WriteByte('[')
		for i, v := range nd.vals {
			if i > 0 {
				buf.WriteByte(',')
			}
			write(buf, v)
		}
		buf.WriteByte(']')
	case 's':
		writeStr(buf, nd.str)
	default:
		buf.WriteString(nd.str)
	}
}

func main() {
	data, _ = io.ReadAll(os.Stdin)
	n = len(data)
	pos = 0

	var root *node
	ok := true
	errPos := 0
	func() {
		defer func() {
			if r := recover(); r != nil {
				if se, isSyn := r.(synErr); isSyn {
					ok = false
					errPos = se.pos
				} else {
					panic(r)
				}
			}
		}()
		skipWS()
		root = parseValue()
		skipWS()
		if pos < n {
			fail(pos)
		}
	}()

	var out bytes.Buffer
	if !ok {
		out.WriteString("ERROR " + strconv.Itoa(errPos) + "\n")
	} else if surPos >= 0 {
		out.WriteString("SURROGATE " + strconv.Itoa(surPos) + "\n")
	} else if dupFound {
		out.WriteString("DUPLICATE ")
		writeStr(&out, dupKey)
		out.WriteString("\n")
	} else {
		write(&out, root)
		out.WriteString("\n")
	}
	os.Stdout.Write(out.Bytes())
	os.Exit(0)
}
```