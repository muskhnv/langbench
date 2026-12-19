The interpreter works in three stages:

1. **Lexer.** It reads tokens by the longest-match rule and stops at the first invalid token. A literal above 2^63−1 counts as an invalid token.
2. **Parser.** A recursive-descent parser checks the grammar and the five static rules as it reads.
   - It reports a syntax error at the first token it cannot accept, which is the first token no valid program could start with.
   - If the input ends too early, the end-of-input marker carries the line of the last real token.
   - A statement that starts with an identifier is parsed as an expression first. If `=` follows, the expression must be a bare name with optional indexes and no parentheses; otherwise the error is at the `=`.
3. **Tree-walking evaluator.**
   - Each call frame keeps a flat list of variable bindings. Entering a block records the current length, and leaving the block truncates back to it.
   - Searching the list backward finds the innermost variable, so scoping follows the "at that moment" rule.
   - Runtime errors stop execution immediately; everything printed before the error is output first, then the error line.

```go
package main

import (
	"bufio"
	"io"
	"math"
	"os"
	"strconv"
)

type Token struct {
	kind string
	text string
	line int
	ival int64
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }
func isAlpha(c byte) bool { return c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') }

var keywords = map[string]bool{"fn": true, "let": true, "if": true, "else": true, "while": true, "break": true, "continue": true, "return": true, "print": true, "array": true, "len": true}

func lex(src string) []Token {
	var toks []Token
	line := 1
	i, n := 0, len(src)
	finish := func() []Token {
		l := 1
		if len(toks) > 0 {
			l = toks[len(toks)-1].line
		}
		return append(toks, Token{kind: "eof", line: l})
	}
	for i < n {
		c := src[i]
		if c == '\n' {
			line++
			i++
			continue
		}
		if c == ' ' || c == '\t' || c == '\r' {
			i++
			continue
		}
		if c == '#' {
			for i < n && src[i] != '\n' {
				i++
			}
			continue
		}
		if isDigit(c) {
			j := i
			for j < n && isDigit(src[j]) {
				j++
			}
			v, err := strconv.ParseInt(src[i:j], 10, 64)
			if err != nil {
				toks = append(toks, Token{kind: "invalid", line: line})
				return finish()
			}
			toks = append(toks, Token{kind: "int", line: line, ival: v})
			i = j
			continue
		}
		if isAlpha(c) {
			j := i
			for j < n && (isAlpha(src[j]) || isDigit(src[j])) {
				j++
			}
			s := src[i:j]
			if keywords[s] {
				toks = append(toks, Token{kind: s, text: s, line: line})
			} else {
				toks = append(toks, Token{kind: "ident", text: s, line: line})
			}
			i = j
			continue
		}
		if i+1 < n {
			two := src[i : i+2]
			if two == "==" || two == "!=" || two == "<=" || two == ">=" || two == "&&" || two == "||" {
				toks = append(toks, Token{kind: two, text: two, line: line})
				i += 2
				continue
			}
		}
		switch c {
		case '+', '-', '*', '/', '%', '<', '>', '=', '!', '(', ')', '[', ']', '{', '}', ',', ';':
			s := string(c)
			toks = append(toks, Token{kind: s, text: s, line: line})
			i++
			continue
		}
		toks = append(toks, Token{kind: "invalid", line: line})
		return finish()
	}
	return finish()
}

const (
	EInt = iota
	EVar
	ECall
	EArr
	ELen
	EList
	EIndex
	EBin
	EUn
	EAnd
	EOr
)

type Expr struct {
	kind  int
	line  int
	ival  int64
	name  string
	op    string
	a, b  *Expr
	args  []*Expr
	paren bool
}

const (
	SLet = iota
	SAssign
	SExpr
	SPrint
	SIf
	SWhile
	SBreak
	SContinue
	SReturn
	SBlock
)

type Stmt struct {
	kind     int
	line     int
	name     string
	e        *Expr
	idx      []*Expr
	idxLines []int
	body     []*Stmt
	els      []*Stmt
	hasElse  bool
}

type Func struct {
	name   string
	params []string
	body   []*Stmt
}

type synErr struct{ line int }

type Parser struct {
	toks   []Token
	pos    int
	funcs  map[string]*Func
	scopes []map[string]bool
	loop   int
	inFunc bool
}

func (p *Parser) cur() Token   { return p.toks[p.pos] }
func (p *Parser) fail(t Token) { panic(synErr{t.line}) }
func (p *Parser) expect(k string) Token {
	t := p.cur()
	if t.kind != k {
		p.fail(t)
	}
	p.pos++
	return t
}

func (p *Parser) program() {
	p.scopes = []map[string]bool{{}}
	for p.cur().kind != "eof" {
		if p.cur().kind == "fn" {
			p.funcdef()
		} else {
			topStmts = append(topStmts, p.statement())
		}
	}
}

var topStmts []*Stmt

func (p *Parser) funcdef() {
	p.pos++
	nt := p.expect("ident")
	if _, ok := p.funcs[nt.text]; ok {
		p.fail(nt)
	}
	f := &Func{name: nt.text}
	p.funcs[nt.text] = f
	p.expect("(")
	sc := map[string]bool{}
	if p.cur().kind != ")" {
		for {
			pt := p.expect("ident")
			if sc[pt.text] {
				p.fail(pt)
			}
			sc[pt.text] = true
			f.params = append(f.params, pt.text)
			if p.cur().kind == "," {
				p.pos++
				continue
			}
			break
		}
	}
	p.expect(")")
	p.inFunc = true
	f.body = p.block(sc)
	p.inFunc = false
}

func (p *Parser) block(sc map[string]bool) []*Stmt {
	p.expect("{")
	p.scopes = append(p.scopes, sc)
	var list []*Stmt
	for p.cur().kind != "}" {
		list = append(list, p.statement())
	}
	p.pos++
	p.scopes = p.scopes[:len(p.scopes)-1]
	return list
}

func isTarget(e *Expr) bool {
	if e.paren {
		return false
	}
	if e.kind == EVar {
		return true
	}
	if e.kind == EIndex {
		return isTarget(e.a)
	}
	return false
}

func (p *Parser) statement() *Stmt {
	t := p.cur()
	switch t.kind {
	case "let":
		p.pos++
		nt := p.expect("ident")
		sc := p.scopes[len(p.scopes)-1]
		if sc[nt.text] {
			p.fail(nt)
		}
		sc[nt.text] = true
		p.expect("=")
		e := p.expr()
		p.expect(";")
		return &Stmt{kind: SLet, line: t.line, name: nt.text, e: e}
	case "print":
		p.pos++
		e := p.expr()
		p.expect(";")
		return &Stmt{kind: SPrint, line: t.line, e: e}
	case "if":
		return p.ifStmt()
	case "while":
		p.pos++
		p.expect("(")
		c := p.expr()
		p.expect(")")
		p.loop++
		body := p.block(map[string]bool{})
		p.loop--
		return &Stmt{kind: SWhile, line: t.line, e: c, body: body}
	case "break", "continue":
		if p.loop == 0 {
			p.fail(t)
		}
		p.pos++
		p.expect(";")
		if t.kind == "break" {
			return &Stmt{kind: SBreak, line: t.line}
		}
		return &Stmt{kind: SContinue, line: t.line}
	case "return":
		if !p.inFunc {
			p.fail(t)
		}
		p.pos++
		var e *Expr
		if p.cur().kind != ";" {
			e = p.expr()
		}
		p.expect(";")
		return &Stmt{kind: SReturn, line: t.line, e: e}
	case "{":
		body := p.block(map[string]bool{})
		return &Stmt{kind: SBlock, line: t.line, body: body}
	}
	e := p.expr()
	if p.cur().kind == "=" {
		if !isTarget(e) {
			p.fail(p.cur())
		}
		p.pos++
		v := p.expr()
		p.expect(";")
		s := &Stmt{kind: SAssign, e: v}
		var idx []*Expr
		var lines []int
		x := e
		for x.kind == EIndex {
			idx = append(idx, x.b)
			lines = append(lines, x.line)
			x = x.a
		}
		for i, j := 0, len(idx)-1; i < j; i, j = i+1, j-1 {
			idx[i], idx[j] = idx[j], idx[i]
			lines[i], lines[j] = lines[j], lines[i]
		}
		s.name = x.name
		s.line = x.line
		s.idx = idx
		s.idxLines = lines
		return s
	}
	p.expect(";")
	return &Stmt{kind: SExpr, line: t.line, e: e}
}

func (p *Parser) ifStmt() *Stmt {
	t := p.expect("if")
	p.expect("(")
	c := p.expr()
	p.expect(")")
	body := p.block(map[string]bool{})
	s := &Stmt{kind: SIf, line: t.line, e: c, body: body}
	if p.cur().kind == "else" {
		p.pos++
		s.hasElse = true
		if p.cur().kind == "if" {
			s.els = []*Stmt{p.ifStmt()}
		} else {
			s.els = p.block(map[string]bool{})
		}
	}
	return s
}

func (p *Parser) expr() *Expr {
	a := p.and()
	for p.cur().kind == "||" {
		t := p.cur()
		p.pos++
		b := p.and()
		a = &Expr{kind: EOr, line: t.line, a: a, b: b}
	}
	return a
}

func (p *Parser) and() *Expr {
	a := p.equality()
	for p.cur().kind == "&&" {
		t := p.cur()
		p.pos++
		b := p.equality()
		a = &Expr{kind: EAnd, line: t.line, a: a, b: b}
	}
	return a
}

func (p *Parser) equality() *Expr {
	a := p.relation()
	k := p.cur().kind
	if k == "==" || k == "!=" {
		t := p.cur()
		p.pos++
		b := p.relation()
		a = &Expr{kind: EBin, line: t.line, op: k, a: a, b: b}
	}
	return a
}

func (p *Parser) relation() *Expr {
	a := p.sum()
	k := p.cur().kind
	if k == "<" || k == "<=" || k == ">" || k == ">=" {
		t := p.cur()
		p.pos++
		b := p.sum()
		a = &Expr{kind: EBin, line: t.line, op: k, a: a, b: b}
	}
	return a
}

func (p *Parser) sum() *Expr {
	a := p.product()
	for {
		k := p.cur().kind
		if k != "+" && k != "-" {
			return a
		}
		t := p.cur()
		p.pos++
		b := p.product()
		a = &Expr{kind: EBin, line: t.line, op: k, a: a, b: b}
	}
}

func (p *Parser) product() *Expr {
	a := p.unary()
	for {
		k := p.cur().kind
		if k != "*" && k != "/" && k != "%" {
			return a
		}
		t := p.cur()
		p.pos++
		b := p.unary()
		a = &Expr{kind: EBin, line: t.line, op: k, a: a, b: b}
	}
}

func (p *Parser) unary() *Expr {
	k := p.cur().kind
	if k == "-" || k == "!" {
		t := p.cur()
		p.pos++
		x := p.unary()
		return &Expr{kind: EUn, line: t.line, op: k, a: x}
	}
	return p.postfix()
}

func (p *Parser) postfix() *Expr {
	a := p.primary()
	for p.cur().kind == "[" {
		t := p.cur()
		p.pos++
		i := p.expr()
		p.expect("]")
		a = &Expr{kind: EIndex, line: t.line, a: a, b: i}
	}
	return a
}

func (p *Parser) args(end string) []*Expr {
	var list []*Expr
	if p.cur().kind == end {
		p.pos++
		return list
	}
	for {
		list = append(list, p.expr())
		if p.cur().kind == "," {
			p.pos++
			continue
		}
		break
	}
	p.expect(end)
	return list
}

func (p *Parser) primary() *Expr {
	t := p.cur()
	switch t.kind {
	case "int":
		p.pos++
		return &Expr{kind: EInt, line: t.line, ival: t.ival}
	case "ident":
		p.pos++
		if p.cur().kind == "(" {
			p.pos++
			a := p.args(")")
			return &Expr{kind: ECall, line: t.line, name: t.text, args: a}
		}
		return &Expr{kind: EVar, line: t.line, name: t.text}
	case "array", "len":
		p.pos++
		p.expect("(")
		e := p.expr()
		p.expect(")")
		k := EArr
		if t.kind == "len" {
			k = ELen
		}
		return &Expr{kind: k, line: t.line, a: e}
	case "(":
		p.pos++
		e := p.expr()
		p.expect(")")
		ne := *e
		ne.paren = true
		return &ne
	case "[":
		p.pos++
		a := p.args("]")
		return &Expr{kind: EList, line: t.line, args: a}
	}
	p.fail(t)
	return nil
}

// Runtime

type Array struct{ elems []Value }
type Value struct {
	arr *Array
	i   int64
}

type binding struct {
	name string
	v    Value
}
type Frame struct{ vars []binding }

func (f *Frame) lookup(name string) int {
	for i := len(f.vars) - 1; i >= 0; i-- {
		if f.vars[i].name == name {
			return i
		}
	}
	return -1
}

type rtErr struct {
	line int
	kind string
}

func fail(line int, kind string) { panic(rtErr{line, kind}) }

type Interp struct {
	funcs  map[string]*Func
	depth  int
	retVal Value
	out    *bufio.Writer
}

const (
	cNorm = iota
	cBreak
	cCont
	cRet
)

func (in *Interp) execBlock(list []*Stmt, f *Frame) int {
	mark := len(f.vars)
	r := cNorm
	for _, s := range list {
		r = in.exec(s, f)
		if r != cNorm {
			break
		}
	}
	f.vars = f.vars[:mark]
	return r
}

func (in *Interp) exec(s *Stmt, f *Frame) int {
	switch s.kind {
	case SLet:
		v := in.eval(s.e, f)
		f.vars = append(f.vars, binding{s.name, v})
	case SAssign:
		idx := f.lookup(s.name)
		if idx < 0 {
			fail(s.line, "undefined variable")
		}
		if len(s.idx) == 0 {
			v := in.eval(s.e, f)
			f.vars[idx].v = v
			return cNorm
		}
		cur := f.vars[idx].v
		k := len(s.idx)
		for j := 0; j < k-1; j++ {
			iv := in.eval(s.idx[j], f)
			cur = index(cur, iv, s.idxLines[j])
		}
		iv := in.eval(s.idx[k-1], f)
		v := in.eval(s.e, f)
		ln := s.idxLines[k-1]
		if cur.arr == nil || iv.arr != nil {
			fail(ln, "type error")
		}
		if iv.i < 0 || iv.i >= int64(len(cur.arr.elems)) {
			fail(ln, "index out of range")
		}
		cur.arr.elems[iv.i] = v
	case SExpr:
		in.eval(s.e, f)
	case SPrint:
		v := in.eval(s.e, f)
		buf := in.writeVal(nil, v, nil)
		buf = append(buf, '\n')
		in.out.Write(buf)
	case SIf:
		c := in.eval(s.e, f)
		if c.arr != nil {
			fail(s.line, "type error")
		}
		if c.i != 0 {
			return in.execBlock(s.body, f)
		} else if s.hasElse {
			return in.execBlock(s.els, f)
		}
	case SWhile:
		for {
			c := in.eval(s.e, f)
			if c.arr != nil {
				fail(s.line, "type error")
			}
			if c.i == 0 {
				break
			}
			r := in.execBlock(s.body, f)
			if r == cBreak {
				break
			}
			if r == cRet {
				return cRet
			}
		}
	case SBreak:
		return cBreak
	case SContinue:
		return cCont
	case SReturn:
		if s.e != nil {
			in.retVal = in.eval(s.e, f)
		} else {
			in.retVal = Value{}
		}
		return cRet
	case SBlock:
		return in.execBlock(s.body, f)
	}
	return cNorm
}

func index(a, i Value, line int) Value {
	if a.arr == nil || i.arr != nil {
		fail(line, "type error")
	}
	if i.i < 0 || i.i >= int64(len(a.arr.elems)) {
		fail(line, "index out of range")
	}
	return a.arr.elems[i.i]
}

func (in *Interp) writeVal(buf []byte, v Value, stack []*Array) []byte {
	if v.arr == nil {
		return strconv.AppendInt(buf, v.i, 10)
	}
	for _, s := range stack {
		if s == v.arr {
			return append(buf, "[...]"...)
		}
	}
	stack = append(stack, v.arr)
	buf = append(buf, '[')
	for i, e := range v.arr.elems {
		if i > 0 {
			buf = append(buf, ", "...)
		}
		buf = in.writeVal(buf, e, stack)
	}
	return append(buf, ']')
}

func b2i(b bool) Value {
	if b {
		return Value{i: 1}
	}
	return Value{i: 0}
}

func binop(op string, a, b Value, line int) Value {
	if op == "==" || op == "!=" {
		var eq bool
		if a.arr == nil && b.arr == nil {
			eq = a.i == b.i
		} else if a.arr != nil && b.arr != nil {
			eq = a.arr == b.arr
		} else {
			fail(line, "type error")
		}
		if op == "==" {
			return b2i(eq)
		}
		return b2i(!eq)
	}
	if a.arr != nil || b.arr != nil {
		fail(line, "type error")
	}
	x, y := a.i, b.i
	switch op {
	case "+":
		r := x + y
		if (x > 0 && y > 0 && r < 0) || (x < 0 && y < 0 && r >= 0) {
			fail(line, "overflow")
		}
		return Value{i: r}
	case "-":
		r := x - y
		if (x >= 0 && y < 0 && r < 0) || (x < 0 && y > 0 && r >= 0) {
			fail(line, "overflow")
		}
		return Value{i: r}
	case "*":
		if x == 0 || y == 0 {
			return Value{i: 0}
		}
		r := x * y
		if r/x != y || (x == -1 && y == math.MinInt64) || (y == -1 && x == math.MinInt64) {
			fail(line, "overflow")
		}
		return Value{i: r}
	case "/":
		if y == 0 {
			fail(line, "division by zero")
		}
		if x == math.MinInt64 && y == -1 {
			fail(line, "overflow")
		}
		return Value{i: x / y}
	case "%":
		if y == 0 {
			fail(line, "division by zero")
		}
		if y == -1 {
			return Value{i: 0}
		}
		return Value{i: x % y}
	case "<":
		return b2i(x < y)
	case "<=":
		return b2i(x <= y)
	case ">":
		return b2i(x > y)
	case ">=":
		return b2i(x >= y)
	}
	return Value{}
}

func (in *Interp) eval(e *Expr, f *Frame) Value {
	switch e.kind {
	case EInt:
		return Value{i: e.ival}
	case EVar:
		idx := f.lookup(e.name)
		if idx < 0 {
			fail(e.line, "undefined variable")
		}
		return f.vars[idx].v
	case EBin:
		a := in.eval(e.a, f)
		b := in.eval(e.b, f)
		return binop(e.op, a, b, e.line)
	case EUn:
		a := in.eval(e.a, f)
		if a.arr != nil {
			fail(e.line, "type error")
		}
		if e.op == "-" {
			if a.i == math.MinInt64 {
				fail(e.line, "overflow")
			}
			return Value{i: -a.i}
		}
		return b2i(a.i == 0)
	case EAnd:
		a := in.eval(e.a, f)
		if a.arr != nil {
			fail(e.line, "type error")
		}
		if a.i == 0 {
			return Value{i: 0}
		}
		b := in.eval(e.b, f)
		if b.arr != nil {
			fail(e.line, "type error")
		}
		return b2i(b.i != 0)
	case EOr:
		a := in.eval(e.a, f)
		if a.arr != nil {
			fail(e.line, "type error")
		}
		if a.i != 0 {
			return Value{i: 1}
		}
		b := in.eval(e.b, f)
		if b.arr != nil {
			fail(e.line, "type error")
		}
		return b2i(b.i != 0)
	case EIndex:
		a := in.eval(e.a, f)
		i := in.eval(e.b, f)
		return index(a, i, e.line)
	case EList:
		arr := &Array{elems: make([]Value, len(e.args))}
		for i, x := range e.args {
			arr.elems[i] = in.eval(x, f)
		}
		return Value{arr: arr}
	case EArr:
		v := in.eval(e.a, f)
		if v.arr != nil {
			fail(e.line, "type error")
		}
		if v.i < 0 {
			fail(e.line, "negative size")
		}
		return Value{arr: &Array{elems: make([]Value, v.i)}}
	case ELen:
		v := in.eval(e.a, f)
		if v.arr == nil {
			fail(e.line, "type error")
		}
		return Value{i: int64(len(v.arr.elems))}
	case ECall:
		fn := in.funcs[e.name]
		if fn == nil {
			fail(e.line, "undefined function")
		}
		if len(fn.params) != len(e.args) {
			fail(e.line, "wrong argument count")
		}
		nf := &Frame{vars: make([]binding, len(e.args), len(e.args)+4)}
		for i, x := range e.args {
			nf.vars[i] = binding{fn.params[i], in.eval(x, f)}
		}
		if in.depth >= 1000 {
			fail(e.line, "stack overflow")
		}
		in.depth++
		r := in.execBlock(fn.body, nf)
		in.depth--
		if r == cRet {
			return in.retVal
		}
		return Value{}
	}
	return Value{}
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()
	toks := lex(string(data))
	p := &Parser{toks: toks, funcs: map[string]*Func{}}
	ok := func() (res bool) {
		defer func() {
			if r := recover(); r != nil {
				if se, isSe := r.(synErr); isSe {
					out.WriteString("SYNTAX ERROR line " + strconv.Itoa(se.line) + "\n")
					res = false
					return
				}
				panic(r)
			}
		}()
		p.program()
		return true
	}()
	if !ok {
		return
	}
	in := &Interp{funcs: p.funcs, out: out}
	func() {
		defer func() {
			if r := recover(); r != nil {
				if re, isRe := r.(rtErr); isRe {
					out.WriteString("RUNTIME ERROR line " + strconv.Itoa(re.line) + ": " + re.kind + "\n")
					return
				}
				panic(r)
			}
		}()
		f := &Frame{}
		for _, s := range topStmts {
			in.exec(s, f)
		}
	}()
}
```