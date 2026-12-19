The program is a single left-to-right recursive-descent parser that builds a tree and then prints the first failing check.

- **Syntax errors.** The parser stops at the first byte that cannot continue the text and reports that byte's offset. If the input runs out first, it reports the input length. Every grammar decision is made by looking at one byte, so the stopping point is exactly the end of the longest valid prefix P.
- **Unpaired surrogates.** Each string remembers a pending high-surrogate escape and its offset. That escape counts as paired only if the very next item in the same string is a low-surrogate escape. Anything else marks it unpaired: a raw character, any other escape, another high surrogate, or the end of the string. A low surrogate that does not complete a pair is also unpaired. The smallest offset seen is kept.
- **Duplicate keys.** Each object tracks the decoded keys it has seen. Keys are parsed in input order, so the first repeat found is the one whose second occurrence starts earliest. It is recorded only once.
- **Priority.** The whole input is parsed before anything is reported. Then a syntax error wins over a surrogate error, which wins over a duplicate key, and otherwise the canonical form is printed.
- **Canonical output.** Decoded strings are kept as UTF-8, so sorting keys by bytes gives code-point order. Numbers keep their raw text. Strings are re-escaped exactly as specified.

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

type errOff int

type node struct {
	kind byte // 'o','a','s','r'
	raw  string
	keys []string
	kids []*node
}

var b []byte
var n, i int
var surOff = -1
var dupKey *string

func fail(p int) { panic(errOff(p)) }

func ws() {
	for i < n && (b[i] == ' ' || b[i] == '\t' || b[i] == '\n') {
		i++
	}
}

func markSur(off int) {
	if surOff < 0 || off < surOff {
		surOff = off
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
	// b[i]=='"'
	i++
	out := make([]byte, 0, 16)
	pend := -1
	pendOff := 0
	flush := func() {
		if pend >= 0 {
			markSur(pendOff)
			out = utf8.AppendRune(out, 0xFFFD)
			pend = -1
		}
	}
	for {
		if i >= n {
			fail(n)
		}
		c := b[i]
		if c == '"' {
			i++
			flush()
			return string(out)
		}
		if c < 0x20 {
			fail(i)
		}
		if c != '\\' {
			flush()
			out = append(out, c)
			i++
			continue
		}
		off := i
		i++
		if i >= n {
			fail(n)
		}
		e := b[i]
		var r rune = -1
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
		case 'u':
			i++
			v := 0
			for k := 0; k < 4; k++ {
				if i >= n {
					fail(n)
				}
				h := hexv(b[i])
				if h < 0 {
					fail(i)
				}
				v = v*16 + h
				i++
			}
			if pend >= 0 {
				if v >= 0xDC00 && v <= 0xDFFF {
					cp := 0x10000 + (pend-0xD800)*0x400 + (v - 0xDC00)
					out = utf8.AppendRune(out, rune(cp))
					pend = -1
					continue
				}
				flush()
			}
			if v >= 0xD800 && v <= 0xDBFF {
				pend = v
				pendOff = off
			} else if v >= 0xDC00 && v <= 0xDFFF {
				markSur(off)
				out = utf8.AppendRune(out, 0xFFFD)
			} else {
				out = utf8.AppendRune(out, rune(v))
			}
			continue
		default:
			fail(i)
		}
		i++
		flush()
		out = append(out, byte(r))
	}
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

func parseNumber() string {
	st := i
	if b[i] == '-' {
		i++
	}
	if i >= n {
		fail(n)
	}
	if b[i] == '0' {
		i++
	} else if b[i] >= '1' && b[i] <= '9' {
		for i < n && isDigit(b[i]) {
			i++
		}
	} else {
		fail(i)
	}
	if i < n && b[i] == '.' {
		i++
		if i >= n {
			fail(n)
		}
		if !isDigit(b[i]) {
			fail(i)
		}
		for i < n && isDigit(b[i]) {
			i++
		}
	}
	if i < n && (b[i] == 'e' || b[i] == 'E') {
		i++
		if i < n && (b[i] == '+' || b[i] == '-') {
			i++
		}
		if i >= n {
			fail(n)
		}
		if !isDigit(b[i]) {
			fail(i)
		}
		for i < n && isDigit(b[i]) {
			i++
		}
	}
	return string(b[st:i])
}

func parseLit(s string) string {
	for k := 0; k < len(s); k++ {
		if i >= n {
			fail(n)
		}
		if b[i] != s[k] {
			fail(i)
		}
		i++
	}
	return s
}

func parseValue() *node {
	if i >= n {
		fail(n)
	}
	c := b[i]
	switch {
	case c == '{':
		i++
		nd := &node{kind: 'o'}
		ws()
		if i >= n {
			fail(n)
		}
		if b[i] == '}' {
			i++
			return nd
		}
		seen := map[string]bool{}
		for {
			if i >= n {
				fail(n)
			}
			if b[i] != '"' {
				fail(i)
			}
			k := parseString()
			if seen[k] {
				if dupKey == nil {
					kk := k
					dupKey = &kk
				}
			}
			seen[k] = true
			ws()
			if i >= n {
				fail(n)
			}
			if b[i] != ':' {
				fail(i)
			}
			i++
			ws()
			v := parseValue()
			nd.keys = append(nd.keys, k)
			nd.kids = append(nd.kids, v)
			ws()
			if i >= n {
				fail(n)
			}
			if b[i] == '}' {
				i++
				return nd
			}
			if b[i] != ',' {
				fail(i)
			}
			i++
			ws()
		}
	case c == '[':
		i++
		nd := &node{kind: 'a'}
		ws()
		if i >= n {
			fail(n)
		}
		if b[i] == ']' {
			i++
			return nd
		}
		for {
			v := parseValue()
			nd.kids = append(nd.kids, v)
			ws()
			if i >= n {
				fail(n)
			}
			if b[i] == ']' {
				i++
				return nd
			}
			if b[i] != ',' {
				fail(i)
			}
			i++
			ws()
		}
	case c == '"':
		return &node{kind: 's', raw: parseString()}
	case c == '-' || isDigit(c):
		return &node{kind: 'r', raw: parseNumber()}
	case c == 't':
		return &node{kind: 'r', raw: parseLit("true")}
	case c == 'f':
		return &node{kind: 'r', raw: parseLit("false")}
	case c == 'n':
		return &node{kind: 'r', raw: parseLit("null")}
	}
	fail(i)
	return nil
}

const hx = "0123456789abcdef"

func writeStr(w *bufio.Writer, s string) {
	w.WriteByte('"')
	for k := 0; k < len(s); k++ {
		c := s[k]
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

type kv struct {
	k string
	v *node
}

func write(w *bufio.Writer, nd *node) {
	switch nd.kind {
	case 'r':
		w.WriteString(nd.raw)
	case 's':
		writeStr(w, nd.raw)
	case 'a':
		w.WriteByte('[')
		for j, c := range nd.kids {
			if j > 0 {
				w.WriteByte(',')
			}
			write(w, c)
		}
		w.WriteByte(']')
	case 'o':
		ps := make([]kv, len(nd.keys))
		for j := range nd.keys {
			ps[j] = kv{nd.keys[j], nd.kids[j]}
		}
		sort.Slice(ps, func(a, c int) bool { return ps[a].k < ps[c].k })
		w.WriteByte('{')
		for j, p := range ps {
			if j > 0 {
				w.WriteByte(',')
			}
			writeStr(w, p.k)
			w.WriteByte(':')
			write(w, p.v)
		}
		w.WriteByte('}')
	}
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	b = data
	n = len(b)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	var root *node
	errAt := -1
	func() {
		defer func() {
			if r := recover(); r != nil {
				if e, ok := r.(errOff); ok {
					errAt = int(e)
				} else {
					panic(r)
				}
			}
		}()
		ws()
		root = parseValue()
		ws()
		if i != n {
			fail(i)
		}
	}()
	if errAt >= 0 {
		fmt.Fprintf(w, "ERROR %d\n", errAt)
		return
	}
	if surOff >= 0 {
		fmt.Fprintf(w, "SURROGATE %d\n", surOff)
		return
	}
	if dupKey != nil {
		w.WriteString("DUPLICATE ")
		writeStr(w, *dupKey)
		w.WriteByte('\n')
		return
	}
	write(w, root)
	w.WriteByte('\n')
}
```