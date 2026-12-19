The program is a single-pass recursive-descent parser. It records the error offset at the exact byte where parsing fails, builds a tree, and then runs the remaining checks in the required order.

1. **Syntax.** Each byte is checked as soon as it is read. Parsing stops at the first byte that cannot continue any valid JSON text. If the input runs out, the offset is the input length.
   - Keywords are matched letter by letter, so `nul` followed by `x` fails at the `x`.
   - Numbers follow the grammar exactly. Characters after a finished number (as in `01` or `1.]`) are left for the enclosing context to reject.
   - After the top-level value and trailing whitespace, any remaining byte is an error at its offset.
2. **Surrogates.** While decoding a string, a high-surrogate escape is held as pending.
   - If the very next item in the string is a low-surrogate escape, the two form a pair.
   - Otherwise the high surrogate is unpaired. That includes a raw character, another escape, or the end of the string.
   - A low surrogate with no pending high is also unpaired.
   - The smallest backslash offset of any unpaired escape is kept. It is only reported if the whole input passed the syntax check.
3. **Duplicates.** Each object keeps a set of its decoded keys. The first repeated key in an object is a candidate. Across all objects, the candidate whose key starts earliest in the input wins.
4. **Canonical output.** Go strings compare byte by byte, and comparing UTF-8 bytes gives code-point order. So members are sorted with a plain string comparison. Numbers are copied as raw slices of the input. Strings are re-escaped using exactly the listed rules, with lowercase hex for other control characters.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
)

type Node struct {
	kind byte // 'o','a','s','r'
	raw  string
	str  string
	arr  []*Node
	keys []string
	vals []*Node
}

type synErr struct{ pos int }

var s []byte
var n int
var pos int
var surrOff = -1
var dupOff = -1
var dupKey string

func fail(p int) {
	panic(synErr{p})
}

func cur() byte {
	if pos >= n {
		fail(n)
	}
	return s[pos]
}

func ws() {
	for pos < n && (s[pos] == ' ' || s[pos] == '\t' || s[pos] == '\n') {
		pos++
	}
}

func recSurr(off int) {
	if surrOff < 0 || off < surrOff {
		surrOff = off
	}
}

func hexv(c byte) int {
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

func parseString() string {
	// at '"'
	pos++
	var b []byte
	pend := -1
	pendOff := -1
	flushPend := func() {
		if pend >= 0 {
			recSurr(pendOff)
			b = append(b, []byte(string(rune(0xFFFD)))...)
			pend = -1
		}
	}
	for {
		c := cur()
		if c == '"' {
			flushPend()
			pos++
			return string(b)
		}
		if c < 0x20 {
			fail(pos)
		}
		if c == '\\' {
			start := pos
			pos++
			e := cur()
			switch e {
			case '"', '\\', '/', 'b', 'f', 'n', 'r', 't':
				flushPend()
				var d byte
				switch e {
				case '"':
					d = '"'
				case '\\':
					d = '\\'
				case '/':
					d = '/'
				case 'b':
					d = 8
				case 'f':
					d = 12
				case 'n':
					d = 10
				case 'r':
					d = 13
				case 't':
					d = 9
				}
				b = append(b, d)
				pos++
			case 'u':
				pos++
				v := 0
				for i := 0; i < 4; i++ {
					h := hexv(cur())
					if h < 0 {
						fail(pos)
					}
					v = v*16 + h
					pos++
				}
				if v >= 0xDC00 && v <= 0xDFFF {
					if pend >= 0 {
						r := 0x10000 + (pend-0xD800)*0x400 + (v - 0xDC00)
						b = append(b, []byte(string(rune(r)))...)
						pend = -1
					} else {
						recSurr(start)
						b = append(b, []byte(string(rune(0xFFFD)))...)
					}
				} else if v >= 0xD800 && v <= 0xDBFF {
					flushPend()
					pend = v
					pendOff = start
				} else {
					flushPend()
					b = append(b, []byte(string(rune(v)))...)
				}
			default:
				fail(pos)
			}
			continue
		}
		flushPend()
		b = append(b, c)
		pos++
	}
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

func parseNumber() string {
	start := pos
	if s[pos] == '-' {
		pos++
	}
	c := cur()
	if c == '0' {
		pos++
	} else if c >= '1' && c <= '9' {
		for pos < n && isDigit(s[pos]) {
			pos++
		}
	} else {
		fail(pos)
	}
	if pos < n && s[pos] == '.' {
		pos++
		if !isDigit(cur()) {
			fail(pos)
		}
		for pos < n && isDigit(s[pos]) {
			pos++
		}
	}
	if pos < n && (s[pos] == 'e' || s[pos] == 'E') {
		pos++
		c := cur()
		if c == '+' || c == '-' {
			pos++
		}
		if !isDigit(cur()) {
			fail(pos)
		}
		for pos < n && isDigit(s[pos]) {
			pos++
		}
	}
	return string(s[start:pos])
}

func parseLit(lit string) string {
	for i := 0; i < len(lit); i++ {
		if cur() != lit[i] {
			fail(pos)
		}
		pos++
	}
	return lit
}

func parseValue() *Node {
	c := cur()
	switch {
	case c == '{':
		pos++
		nd := &Node{kind: 'o'}
		ws()
		if cur() == '}' {
			pos++
			return nd
		}
		seen := map[string]bool{}
		found := false
		for {
			ws()
			if cur() != '"' {
				fail(pos)
			}
			kstart := pos
			k := parseString()
			if !found && seen[k] {
				found = true
				if dupOff < 0 || kstart < dupOff {
					dupOff = kstart
					dupKey = k
				}
			}
			seen[k] = true
			ws()
			if cur() != ':' {
				fail(pos)
			}
			pos++
			ws()
			v := parseValue()
			ws()
			nd.keys = append(nd.keys, k)
			nd.vals = append(nd.vals, v)
			c := cur()
			if c == ',' {
				pos++
				continue
			}
			if c == '}' {
				pos++
				return nd
			}
			fail(pos)
		}
	case c == '[':
		pos++
		nd := &Node{kind: 'a'}
		ws()
		if cur() == ']' {
			pos++
			return nd
		}
		for {
			ws()
			v := parseValue()
			nd.arr = append(nd.arr, v)
			ws()
			c := cur()
			if c == ',' {
				pos++
				continue
			}
			if c == ']' {
				pos++
				return nd
			}
			fail(pos)
		}
	case c == '"':
		return &Node{kind: 's', str: parseString()}
	case c == '-' || isDigit(c):
		return &Node{kind: 'r', raw: parseNumber()}
	case c == 't':
		return &Node{kind: 'r', raw: parseLit("true")}
	case c == 'f':
		return &Node{kind: 'r', raw: parseLit("false")}
	case c == 'n':
		return &Node{kind: 'r', raw: parseLit("null")}
	}
	fail(pos)
	return nil
}

const hx = "0123456789abcdef"

func writeStr(w *strings.Builder, str string) {
	w.WriteByte('"')
	for i := 0; i < len(str); i++ {
		c := str[i]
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

func write(w *strings.Builder, nd *Node) {
	switch nd.kind {
	case 'r':
		w.WriteString(nd.raw)
	case 's':
		writeStr(w, nd.str)
	case 'a':
		w.WriteByte('[')
		for i, v := range nd.arr {
			if i > 0 {
				w.WriteByte(',')
			}
			write(w, v)
		}
		w.WriteByte(']')
	case 'o':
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
			write(w, nd.vals[i])
		}
		w.WriteByte('}')
	}
}

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	s = data
	n = len(s)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	var root *Node
	errPos := -1
	func() {
		defer func() {
			if r := recover(); r != nil {
				if se, ok := r.(synErr); ok {
					errPos = se.pos
				} else {
					panic(r)
				}
			}
		}()
		ws()
		root = parseValue()
		ws()
		if pos < n {
			fail(pos)
		}
	}()
	if errPos >= 0 {
		out.WriteString("ERROR " + strconv.Itoa(errPos) + "\n")
		return
	}
	if surrOff >= 0 {
		out.WriteString("SURROGATE " + strconv.Itoa(surrOff) + "\n")
		return
	}
	if dupOff >= 0 {
		var w strings.Builder
		writeStr(&w, dupKey)
		out.WriteString("DUPLICATE " + w.String() + "\n")
		return
	}
	var w strings.Builder
	write(&w, root)
	out.WriteString(w.String())
	out.WriteString("\n")
}
```