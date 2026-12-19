The program is a recursive-descent parser that reads the input once, left to right. It checks syntax, records the first unpaired surrogate and the first duplicate key, and builds a tree for the canonical output.

**Syntax errors (longest valid prefix).** A failure is reported in one of two ways:
- If the input ends while the text is still incomplete, the offset is the input length.
- Otherwise it is the offset of the first byte that cannot continue the text. This is the byte the parser was looking at when it failed.

A few cases are handled by the caller rather than inside the token:
- **Numbers and keywords:** whatever follows them is checked by the code that called the value parser. So `01` fails at offset 1 and `nulll` at offset 4.
- **Arrays:** `]` right after a `,` fails because `]` cannot start a value.
- **Objects:** after `{` (plus whitespace) only `}` or `"` may follow, and after `,` only `"`.

**Strings.** Any byte below 0x20 inside a string is a syntax error. Every other byte, including non-ASCII bytes, is accepted raw, since the input is guaranteed to be valid UTF-8. Outside strings, a non-ASCII byte is simply an unexpected character.

**Surrogates.** A high-surrogate escape forms a pair only when the very next item in the same string is a low-surrogate escape. All other surrogate escapes are unpaired. The offset of the backslash of the first unpaired one is remembered, but it is only reported after the whole input passes the syntax check.

**Duplicate keys.** Each object keeps a set of its decoded keys. Keys are met in input order, so the first duplicate found is the one whose second occurrence starts earliest.

**Canonical output.**
- Object members are sorted by comparing the decoded keys' UTF-8 bytes, which is the same as code point order.
- Numbers are copied exactly as written.
- Strings are re-escaped using exactly the set of escapes the task specifies; everything else is written raw.

```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"sort"
	"unicode/utf8"
)

type synErr struct{ off int }

const (
	kStr = iota
	kNum
	kLit
	kArr
	kObj
)

type node struct {
	kind int
	s    string
	arr  []*node
	keys []string
	vals []*node
}

var (
	in       []byte
	n        int
	pos      int
	surOff   = -1
	dupFound bool
	dupKey   string
)

func fail(p int) { panic(synErr{p}) }

func need() byte {
	if pos >= n {
		fail(n)
	}
	return in[pos]
}

func ws() {
	for pos < n && (in[pos] == ' ' || in[pos] == '\t' || in[pos] == '\n') {
		pos++
	}
}

func isHex(c byte) bool {
	return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')
}
func hexVal(c byte) int {
	switch {
	case c >= '0' && c <= '9':
		return int(c - '0')
	case c >= 'a' && c <= 'f':
		return int(c-'a') + 10
	default:
		return int(c-'A') + 10
	}
}

func parseString() string {
	// in[pos]=='"'
	pos++
	var out []byte
	pendHigh := -1 // value of pending high surrogate
	pendOff := -1
	flushPend := func() {
		if pendHigh >= 0 {
			if surOff < 0 {
				surOff = pendOff
			}
			out = utf8.AppendRune(out, 0xFFFD)
			pendHigh = -1
		}
	}
	for {
		c := need()
		if c < 0x20 {
			fail(pos)
		}
		if c == '"' {
			pos++
			flushPend()
			return string(out)
		}
		if c != '\\' {
			flushPend()
			out = append(out, c)
			pos++
			continue
		}
		bs := pos
		pos++
		e := need()
		switch e {
		case '"', '\\', '/', 'b', 'f', 'n', 'r', 't':
			flushPend()
			var r byte
			switch e {
			case '"':
				r = '"'
			case '\\':
				r = '\\'
			case '/':
				r = '/'
			case 'b':
				r = 8
			case 'f':
				r = 12
			case 'n':
				r = 10
			case 'r':
				r = 13
			case 't':
				r = 9
			}
			out = append(out, r)
			pos++
		case 'u':
			pos++
			v := 0
			for i := 0; i < 4; i++ {
				h := need()
				if !isHex(h) {
					fail(pos)
				}
				v = v*16 + hexVal(h)
				pos++
			}
			if v >= 0xDC00 && v <= 0xDFFF {
				if pendHigh >= 0 {
					r := 0x10000 + (pendHigh-0xD800)*0x400 + (v - 0xDC00)
					out = utf8.AppendRune(out, rune(r))
					pendHigh = -1
				} else {
					if surOff < 0 {
						surOff = bs
					}
					out = utf8.AppendRune(out, 0xFFFD)
				}
			} else if v >= 0xD800 && v <= 0xDBFF {
				flushPend()
				pendHigh = v
				pendOff = bs
			} else {
				flushPend()
				out = utf8.AppendRune(out, rune(v))
			}
		default:
			fail(pos)
		}
	}
}

func digit(c byte) bool { return c >= '0' && c <= '9' }

func parseNumber() string {
	st := pos
	if in[pos] == '-' {
		pos++
	}
	c := need()
	if !digit(c) {
		fail(pos)
	}
	if c == '0' {
		pos++
	} else {
		for pos < n && digit(in[pos]) {
			pos++
		}
	}
	if pos < n && in[pos] == '.' {
		pos++
		if !digit(need()) {
			fail(pos)
		}
		for pos < n && digit(in[pos]) {
			pos++
		}
	}
	if pos < n && (in[pos] == 'e' || in[pos] == 'E') {
		pos++
		c := need()
		if c == '+' || c == '-' {
			pos++
		}
		if !digit(need()) {
			fail(pos)
		}
		for pos < n && digit(in[pos]) {
			pos++
		}
	}
	return string(in[st:pos])
}

func parseLit(w string) string {
	for i := 0; i < len(w); i++ {
		c := need()
		if c != w[i] {
			fail(pos)
		}
		pos++
	}
	return w
}

func parseValue() *node {
	c := need()
	switch {
	case c == '{':
		pos++
		nd := &node{kind: kObj}
		ws()
		if need() == '}' {
			pos++
			return nd
		}
		seen := map[string]bool{}
		for {
			if need() != '"' {
				fail(pos)
			}
			k := parseString()
			if seen[k] && !dupFound {
				dupFound = true
				dupKey = k
			}
			seen[k] = true
			ws()
			if need() != ':' {
				fail(pos)
			}
			pos++
			ws()
			v := parseValue()
			nd.keys = append(nd.keys, k)
			nd.vals = append(nd.vals, v)
			ws()
			d := need()
			if d == '}' {
				pos++
				return nd
			}
			if d != ',' {
				fail(pos)
			}
			pos++
			ws()
		}
	case c == '[':
		pos++
		nd := &node{kind: kArr}
		ws()
		if need() == ']' {
			pos++
			return nd
		}
		for {
			v := parseValue()
			nd.arr = append(nd.arr, v)
			ws()
			d := need()
			if d == ']' {
				pos++
				return nd
			}
			if d != ',' {
				fail(pos)
			}
			pos++
			ws()
		}
	case c == '"':
		return &node{kind: kStr, s: parseString()}
	case c == '-' || digit(c):
		return &node{kind: kNum, s: parseNumber()}
	case c == 't':
		return &node{kind: kLit, s: parseLit("true")}
	case c == 'f':
		return &node{kind: kLit, s: parseLit("false")}
	case c == 'n':
		return &node{kind: kLit, s: parseLit("null")}
	}
	fail(pos)
	return nil
}

const hx = "0123456789abcdef"

func writeStr(w *bufio.Writer, s string) {
	w.WriteByte('"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch c {
		case '"':
			w.WriteString("\\\"")
		case '\\':
			w.WriteString("\\\\")
		case 8:
			w.WriteString("\\b")
		case 12:
			w.WriteString("\\f")
		case 10:
			w.WriteString("\\n")
		case 13:
			w.WriteString("\\r")
		case 9:
			w.WriteString("\\t")
		default:
			if c < 0x20 {
				w.WriteString("\\u00")
				w.WriteByte(hx[c>>4])
				w.WriteByte(hx[c&15])
			} else {
				w.WriteByte(c)
			}
		}
	}
	w.WriteByte('"')
}

func emit(w *bufio.Writer, nd *node) {
	switch nd.kind {
	case kStr:
		writeStr(w, nd.s)
	case kNum, kLit:
		w.WriteString(nd.s)
	case kArr:
		w.WriteByte('[')
		for i, v := range nd.arr {
			if i > 0 {
				w.WriteByte(',')
			}
			emit(w, v)
		}
		w.WriteByte(']')
	case kObj:
		idx := make([]int, len(nd.keys))
		for i := range idx {
			idx[i] = i
		}
		sort.Slice(idx, func(a, b int) bool { return nd.keys[idx[a]] < nd.keys[idx[b]] })
		w.WriteByte('{')
		for j, i := range idx {
			if j > 0 {
				w.WriteByte(',')
			}
			writeStr(w, nd.keys[i])
			w.WriteByte(':')
			emit(w, nd.vals[i])
		}
		w.WriteByte('}')
	}
}

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	in = data
	n = len(in)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	var root *node
	errOff := -1
	func() {
		defer func() {
			if r := recover(); r != nil {
				if se, ok := r.(synErr); ok {
					errOff = se.off
				} else {
					panic(r)
				}
			}
		}()
		ws()
		root = parseValue()
		ws()
		if pos != n {
			fail(pos)
		}
	}()
	if errOff >= 0 {
		fmt.Fprintf(w, "ERROR %d\n", errOff)
		return
	}
	if surOff >= 0 {
		fmt.Fprintf(w, "SURROGATE %d\n", surOff)
		return
	}
	if dupFound {
		w.WriteString("DUPLICATE ")
		writeStr(w, dupKey)
		w.WriteByte('\n')
		return
	}
	emit(w, root)
	w.WriteByte('\n')
}
```