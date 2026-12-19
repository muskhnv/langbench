```go
package main

import (
	"fmt"
	"io"
	"os"
	"sort"
	"strings"
	"unicode/utf8"
)

type synErr struct{ off int }

type node struct {
	kind  byte
	str   string
	items []*node
	keys  []string
	vals  []*node
}

var (
	data    []byte
	n, pos  int
	surrMin = -1
	dupPos  = -1
	dupKey  string
)

func fail() {
	panic(synErr{pos})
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

func hexVal(c byte) (int, bool) {
	switch {
	case c >= '0' && c <= '9':
		return int(c - '0'), true
	case c >= 'a' && c <= 'f':
		return int(c-'a') + 10, true
	case c >= 'A' && c <= 'F':
		return int(c-'A') + 10, true
	}
	return 0, false
}

func read4() int {
	v := 0
	for i := 0; i < 4; i++ {
		if pos >= n {
			fail()
		}
		h, ok := hexVal(data[pos])
		if !ok {
			fail()
		}
		v = v*16 + h
		pos++
	}
	return v
}

func peek4(at int) (int, bool) {
	if at+4 > n {
		return 0, false
	}
	v := 0
	for i := 0; i < 4; i++ {
		h, ok := hexVal(data[at+i])
		if !ok {
			return 0, false
		}
		v = v*16 + h
	}
	return v, true
}

func markSurr(off int) {
	if surrMin < 0 || off < surrMin {
		surrMin = off
	}
}

func parseString() string {
	pos++ // opening quote
	var buf []byte
	for {
		if pos >= n {
			fail()
		}
		c := data[pos]
		if c == '"' {
			pos++
			return string(buf)
		}
		if c < 0x20 {
			fail()
		}
		if c != '\\' {
			buf = append(buf, c)
			pos++
			continue
		}
		bs := pos
		pos++
		if pos >= n {
			fail()
		}
		e := data[pos]
		switch e {
		case '"', '\\', '/':
			buf = append(buf, e)
			pos++
		case 'b':
			buf = append(buf, 8)
			pos++
		case 'f':
			buf = append(buf, 12)
			pos++
		case 'n':
			buf = append(buf, '\n')
			pos++
		case 'r':
			buf = append(buf, '\r')
			pos++
		case 't':
			buf = append(buf, '\t')
			pos++
		case 'u':
			pos++
			v := read4()
			if v >= 0xD800 && v <= 0xDBFF {
				paired := false
				if pos+1 < n && data[pos] == '\\' && data[pos+1] == 'u' {
					if lo, ok := peek4(pos + 2); ok && lo >= 0xDC00 && lo <= 0xDFFF {
						r := 0x10000 + (v-0xD800)*0x400 + (lo - 0xDC00)
						buf = utf8.AppendRune(buf, rune(r))
						pos += 6
						paired = true
					}
				}
				if !paired {
					markSurr(bs)
				}
			} else if v >= 0xDC00 && v <= 0xDFFF {
				markSurr(bs)
			} else {
				buf = utf8.AppendRune(buf, rune(v))
			}
		default:
			fail()
		}
	}
}

func parseNumber() string {
	start := pos
	if data[pos] == '-' {
		pos++
	}
	if pos >= n {
		fail()
	}
	if data[pos] == '0' {
		pos++
	} else if data[pos] >= '1' && data[pos] <= '9' {
		for pos < n && data[pos] >= '0' && data[pos] <= '9' {
			pos++
		}
	} else {
		fail()
	}
	if pos < n && data[pos] == '.' {
		pos++
		if pos >= n || data[pos] < '0' || data[pos] > '9' {
			fail()
		}
		for pos < n && data[pos] >= '0' && data[pos] <= '9' {
			pos++
		}
	}
	if pos < n && (data[pos] == 'e' || data[pos] == 'E') {
		pos++
		if pos < n && (data[pos] == '+' || data[pos] == '-') {
			pos++
		}
		if pos >= n || data[pos] < '0' || data[pos] > '9' {
			fail()
		}
		for pos < n && data[pos] >= '0' && data[pos] <= '9' {
			pos++
		}
	}
	return string(data[start:pos])
}

func expectLit(lit string) {
	for i := 0; i < len(lit); i++ {
		if pos >= n || data[pos] != lit[i] {
			fail()
		}
		pos++
	}
}

func parseValue() *node {
	if pos >= n {
		fail()
	}
	c := data[pos]
	switch {
	case c == '{':
		return parseObject()
	case c == '[':
		return parseArray()
	case c == '"':
		return &node{kind: 's', str: parseString()}
	case c == '-' || (c >= '0' && c <= '9'):
		return &node{kind: 'n', str: parseNumber()}
	case c == 't':
		expectLit("true")
		return &node{kind: 't'}
	case c == 'f':
		expectLit("false")
		return &node{kind: 'f'}
	case c == 'n':
		expectLit("null")
		return &node{kind: 'z'}
	}
	fail()
	return nil
}

func parseObject() *node {
	pos++ // '{'
	nd := &node{kind: 'o'}
	seen := map[string]bool{}
	skipWS()
	if pos < n && data[pos] == '}' {
		pos++
		return nd
	}
	for {
		if pos >= n || data[pos] != '"' {
			fail()
		}
		ks := pos
		key := parseString()
		if seen[key] {
			if dupPos < 0 || ks < dupPos {
				dupPos = ks
				dupKey = key
			}
		}
		seen[key] = true
		skipWS()
		if pos >= n || data[pos] != ':' {
			fail()
		}
		pos++
		skipWS()
		v := parseValue()
		nd.keys = append(nd.keys, key)
		nd.vals = append(nd.vals, v)
		skipWS()
		if pos >= n {
			fail()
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
		fail()
	}
}

func parseArray() *node {
	pos++ // '['
	nd := &node{kind: 'a'}
	skipWS()
	if pos < n && data[pos] == ']' {
		pos++
		return nd
	}
	for {
		v := parseValue()
		nd.items = append(nd.items, v)
		skipWS()
		if pos >= n {
			fail()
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
		fail()
	}
}

func parseAll() (root *node, off int, bad bool) {
	defer func() {
		if r := recover(); r != nil {
			if se, ok := r.(synErr); ok {
				off = se.off
				bad = true
				root = nil
				return
			}
			panic(r)
		}
	}()
	skipWS()
	root = parseValue()
	skipWS()
	if pos != n {
		fail()
	}
	return root, 0, false
}

const hexd = "0123456789abcdef"

func writeStr(sb *strings.Builder, s string) {
	sb.WriteByte('"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch c {
		case '"':
			sb.WriteString(`\"`)
		case '\\':
			sb.WriteString(`\\`)
		case 8:
			sb.WriteString(`\b`)
		case 12:
			sb.WriteString(`\f`)
		case '\n':
			sb.WriteString(`\n`)
		case '\r':
			sb.WriteString(`\r`)
		case '\t':
			sb.WriteString(`\t`)
		default:
			if c < 0x20 {
				sb.WriteString("\\u00")
				sb.WriteByte(hexd[c>>4])
				sb.WriteByte(hexd[c&15])
			} else {
				sb.WriteByte(c)
			}
		}
	}
	sb.WriteByte('"')
}

func emit(sb *strings.Builder, nd *node) {
	switch nd.kind {
	case 'o':
		idx := make([]int, len(nd.keys))
		for i := range idx {
			idx[i] = i
		}
		sort.Slice(idx, func(a, b int) bool {
			return nd.keys[idx[a]] < nd.keys[idx[b]]
		})
		sb.WriteByte('{')
		for j, i := range idx {
			if j > 0 {
				sb.WriteByte(',')
			}
			writeStr(sb, nd.keys[i])
			sb.WriteByte(':')
			emit(sb, nd.vals[i])
		}
		sb.WriteByte('}')
	case 'a':
		sb.WriteByte('[')
		for i, it := range nd.items {
			if i > 0 {
				sb.WriteByte(',')
			}
			emit(sb, it)
		}
		sb.WriteByte(']')
	case 's':
		writeStr(sb, nd.str)
	case 'n':
		sb.WriteString(nd.str)
	case 't':
		sb.WriteString("true")
	case 'f':
		sb.WriteString("false")
	case 'z':
		sb.WriteString("null")
	}
}

func main() {
	data, _ = io.ReadAll(os.Stdin)
	n = len(data)
	root, off, bad := parseAll()
	var out string
	if bad {
		out = fmt.Sprintf("ERROR %d", off)
	} else if surrMin >= 0 {
		out = fmt.Sprintf("SURROGATE %d", surrMin)
	} else if dupPos >= 0 {
		var sb strings.Builder
		sb.WriteString("DUPLICATE ")
		writeStr(&sb, dupKey)
		out = sb.String()
	} else {
		var sb strings.Builder
		emit(&sb, root)
		out = sb.String()
	}
	os.Stdout.WriteString(out + "\n")
	os.Exit(0)
}
```