package main

import (
	"bufio"
	"bytes"
	"fmt"
	"io"
	"os"
	"sort"
)

// One pass of recursive descent validates the input, decodes strings and
// builds a tree; a syntax error is final, so it is reported at once. Every
// object's members are sorted by decoded key when the object closes, which
// also brings duplicate keys next to each other.

type kind uint8

const (
	kString kind = iota
	kRaw         // number or literal, copied from the input
	kArray
	kObject
)

type value struct {
	kind   kind
	text   []byte   // decoded string, or the raw number/literal
	keys   [][]byte // object members' decoded keys, parallel to items
	keyPos []int    // input offset of each key
	items  []*value
}

// syntaxError carries the byte offset of the first byte that cannot continue
// any valid JSON text.
type syntaxError int

type parser struct {
	in             []byte
	pos            int
	firstSurrogate int // offset of the first unpaired surrogate escape, or -1
	dupPos         int // offset of the earliest repeated key, or -1
	dupKey         []byte
}

func (p *parser) fail(off int) { panic(syntaxError(off)) }

func (p *parser) expectMore() {
	if p.pos >= len(p.in) {
		p.fail(len(p.in))
	}
}

func (p *parser) skipWS() {
	for p.pos < len(p.in) {
		switch p.in[p.pos] {
		case ' ', '\t', '\n':
			p.pos++
		default:
			return
		}
	}
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

func (p *parser) digitAt(i int) bool { return i < len(p.in) && isDigit(p.in[i]) }

// hex4 reads up to four hex digits at in[i:] and reports how many there were.
func (p *parser) hex4(i int) (v rune, k int) {
	for ; k < 4 && i+k < len(p.in); k++ {
		c := p.in[i+k]
		switch {
		case c >= '0' && c <= '9':
			v = v*16 + rune(c-'0')
		case c >= 'a' && c <= 'f':
			v = v*16 + rune(c-'a'+10)
		case c >= 'A' && c <= 'F':
			v = v*16 + rune(c-'A'+10)
		default:
			return v, k
		}
	}
	return v, k
}

func appendUTF8(b []byte, cp rune) []byte {
	// Unlike utf8.AppendRune, this also encodes lone surrogates; they only
	// occur in documents that are rejected anyway.
	switch {
	case cp < 0x80:
		return append(b, byte(cp))
	case cp < 0x800:
		return append(b, byte(0xC0|cp>>6), byte(0x80|cp&0x3F))
	case cp < 0x10000:
		return append(b, byte(0xE0|cp>>12), byte(0x80|cp>>6&0x3F), byte(0x80|cp&0x3F))
	default:
		return append(b, byte(0xF0|cp>>18), byte(0x80|cp>>12&0x3F), byte(0x80|cp>>6&0x3F), byte(0x80|cp&0x3F))
	}
}

var literals = map[byte]string{'t': "true", 'f': "false", 'n': "null"}

var shortEscapes = map[byte]byte{'"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t'}

// parseString expects in[pos] == '"' and returns the decoded string.
func (p *parser) parseString() []byte {
	in := p.in
	p.pos++
	start := p.pos
	var out []byte
	for {
		p.expectMore()
		c := in[p.pos]
		if c == '"' {
			break
		}
		if c < 0x20 {
			p.fail(p.pos)
		}
		if c != '\\' {
			p.pos++
			continue
		}
		out = append(out, in[start:p.pos]...)
		bs := p.pos
		p.pos++
		p.expectMore()
		e := in[p.pos]
		p.pos++
		if e != 'u' {
			r, ok := shortEscapes[e]
			if !ok {
				p.fail(p.pos - 1)
			}
			out = append(out, r)
			start = p.pos
			continue
		}
		v, k := p.hex4(p.pos)
		if k < 4 {
			p.fail(p.pos + k)
		}
		p.pos += 4
		if v >= 0xD800 && v <= 0xDBFF && p.pos+1 < len(in) && in[p.pos] == '\\' && in[p.pos+1] == 'u' {
			if low, k := p.hex4(p.pos + 2); k == 4 && low >= 0xDC00 && low <= 0xDFFF {
				out = appendUTF8(out, 0x10000+(v-0xD800)<<10+(low-0xDC00))
				p.pos += 6
				start = p.pos
				continue
			}
		}
		if v >= 0xD800 && v <= 0xDFFF && p.firstSurrogate < 0 {
			p.firstSurrogate = bs
		}
		out = appendUTF8(out, v)
		start = p.pos
	}
	if out == nil {
		out = in[start:p.pos] // no escapes: share the input
	} else {
		out = append(out, in[start:p.pos]...)
	}
	p.pos++
	return out
}

func (p *parser) parseNumber() {
	in := p.in
	if in[p.pos] == '-' {
		p.pos++
	}
	p.expectMore()
	switch {
	case in[p.pos] == '0':
		p.pos++
	case isDigit(in[p.pos]):
		for p.digitAt(p.pos) {
			p.pos++
		}
	default:
		p.fail(p.pos)
	}
	if p.pos < len(in) && in[p.pos] == '.' {
		p.pos++
		p.expectMore()
		if !isDigit(in[p.pos]) {
			p.fail(p.pos)
		}
		for p.digitAt(p.pos) {
			p.pos++
		}
	}
	if p.pos < len(in) && (in[p.pos] == 'e' || in[p.pos] == 'E') {
		p.pos++
		if p.pos < len(in) && (in[p.pos] == '+' || in[p.pos] == '-') {
			p.pos++
		}
		p.expectMore()
		if !isDigit(in[p.pos]) {
			p.fail(p.pos)
		}
		for p.digitAt(p.pos) {
			p.pos++
		}
	}
}

// byKey sorts an object's members by decoded key, then by input position.
type byKey struct{ v *value }

func (s byKey) Len() int { return len(s.v.items) }
func (s byKey) Less(i, j int) bool {
	if c := bytes.Compare(s.v.keys[i], s.v.keys[j]); c != 0 {
		return c < 0
	}
	return s.v.keyPos[i] < s.v.keyPos[j]
}
func (s byKey) Swap(i, j int) {
	v := s.v
	v.keys[i], v.keys[j] = v.keys[j], v.keys[i]
	v.keyPos[i], v.keyPos[j] = v.keyPos[j], v.keyPos[i]
	v.items[i], v.items[j] = v.items[j], v.items[i]
}

func (p *parser) closeObject(v *value) {
	sort.Sort(byKey{v})
	// Equal keys are now adjacent and in input order.
	for i := 1; i < len(v.keys); i++ {
		if bytes.Equal(v.keys[i], v.keys[i-1]) && (p.dupPos < 0 || v.keyPos[i] < p.dupPos) {
			p.dupPos, p.dupKey = v.keyPos[i], v.keys[i]
		}
	}
}

func (p *parser) parseValue() *value {
	p.expectMore()
	in := p.in
	start := p.pos
	switch c := in[p.pos]; {
	case c == '[' || c == '{':
		obj := c == '{'
		closer := byte(']')
		v := &value{kind: kArray}
		if obj {
			closer, v.kind = '}', kObject
		}
		p.pos++
		p.skipWS()
		p.expectMore()
		if in[p.pos] != closer {
			for {
				if obj {
					p.expectMore()
					if in[p.pos] != '"' {
						p.fail(p.pos)
					}
					v.keyPos = append(v.keyPos, p.pos)
					v.keys = append(v.keys, p.parseString())
					p.skipWS()
					p.expectMore()
					if in[p.pos] != ':' {
						p.fail(p.pos)
					}
					p.pos++
					p.skipWS()
				}
				v.items = append(v.items, p.parseValue())
				p.skipWS()
				p.expectMore()
				if in[p.pos] == closer {
					break
				}
				if in[p.pos] != ',' {
					p.fail(p.pos)
				}
				p.pos++
				p.skipWS()
			}
		}
		p.pos++
		if obj {
			p.closeObject(v)
		}
		return v
	case c == '"':
		return &value{kind: kString, text: p.parseString()}
	case c == '-' || isDigit(c):
		p.parseNumber()
	case c == 't' || c == 'f' || c == 'n':
		lit := literals[c]
		for i := 0; i < len(lit); i++ {
			p.expectMore()
			if in[p.pos] != lit[i] {
				p.fail(p.pos)
			}
			p.pos++
		}
	default:
		p.fail(p.pos)
	}
	return &value{kind: kRaw, text: in[start:p.pos]}
}

// parse returns the root value, or the offset of a syntax error.
func (p *parser) parse() (root *value, errOff int) {
	defer func() {
		if r := recover(); r != nil {
			off, ok := r.(syntaxError)
			if !ok {
				panic(r)
			}
			root, errOff = nil, int(off)
		}
	}()
	p.skipWS()
	root = p.parseValue()
	p.skipWS()
	if p.pos < len(p.in) {
		p.fail(p.pos)
	}
	return root, -1
}

const hexDigits = "0123456789abcdef"

func writeString(w *bufio.Writer, s []byte) {
	w.WriteByte('"')
	for _, c := range s {
		switch c {
		case '"':
			w.WriteString(`\"`)
		case '\\':
			w.WriteString(`\\`)
		case '\b':
			w.WriteString(`\b`)
		case '\f':
			w.WriteString(`\f`)
		case '\n':
			w.WriteString(`\n`)
		case '\r':
			w.WriteString(`\r`)
		case '\t':
			w.WriteString(`\t`)
		default:
			if c < 0x20 {
				w.WriteString(`\u00`)
				w.WriteByte(hexDigits[c>>4])
				w.WriteByte(hexDigits[c&15])
			} else {
				w.WriteByte(c)
			}
		}
	}
	w.WriteByte('"')
}

func emit(w *bufio.Writer, v *value) {
	switch v.kind {
	case kString:
		writeString(w, v.text)
	case kRaw:
		w.Write(v.text)
	case kArray, kObject:
		open, closer := byte('['), byte(']')
		if v.kind == kObject {
			open, closer = '{', '}'
		}
		w.WriteByte(open)
		for i, item := range v.items {
			if i > 0 {
				w.WriteByte(',')
			}
			if v.kind == kObject {
				writeString(w, v.keys[i])
				w.WriteByte(':')
			}
			emit(w, item)
		}
		w.WriteByte(closer)
	}
}

func main() {
	in, err := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<16))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()

	p := &parser{in: in, firstSurrogate: -1, dupPos: -1}
	root, errOff := p.parse()
	switch {
	case errOff >= 0:
		fmt.Fprintf(out, "ERROR %d\n", errOff)
	case p.firstSurrogate >= 0:
		fmt.Fprintf(out, "SURROGATE %d\n", p.firstSurrogate)
	case p.dupPos >= 0:
		out.WriteString("DUPLICATE ")
		writeString(out, p.dupKey)
		out.WriteByte('\n')
	default:
		emit(out, root)
		out.WriteByte('\n')
	}
}
