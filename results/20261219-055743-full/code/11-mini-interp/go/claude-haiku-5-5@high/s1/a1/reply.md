This is a single-file Go interpreter. It lexes the program, parses it with a recursive-descent parser that also enforces the static rules as tokens are consumed, and then runs it with a tree-walking evaluator. I have not compiled or run it, so treat it as untested.

```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"math"
	"os"
	"strconv"
	"strings"
)

// ---------- Tokens ----------

type Token struct {
	kind string
	text string
	line int
	ival int64
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }
func isAlpha(c byte) bool {
	return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'
}

var keywords = map[string]bool{
	"fn": true, "let": true, "if": true, "else": true, "while": true,
	"break": true, "continue": true, "return": true, "print": true,
	"array": true, "len": true,
}

func lex(src string) []Token {
	var toks []Token
	line := 1
	n := len(src)
	i := 0
	for i < n {
		c := src[i]
		switch {
		case c == '\n':
			line++
			i++
		case c == ' ' || c == '\t' || c == '\r':
			i++
		case c == '#':
			for i < n && src[i] != '\n' {
				i++
			}
		case isDigit(c):
			j := i
			for j < n && isDigit(src[j]) {
				j++
			}
			v, err := strconv.ParseInt(src[i:j], 10, 64)
			if err != nil {
				toks = append(toks, Token{kind: "INVALID", line: line})
			} else {
				toks = append(toks, Token{kind: "INT", line: line, ival: v})
			}
			i = j
		case isAlpha(c):
			j := i
			for j < n && (isAlpha(src[j]) || isDigit(src[j])) {
				j++
			}
			word := src[i:j]
			kind := "IDENT"
			if keywords[word] {
				kind = word
			}
			toks = append(toks, Token{kind: kind, text: word, line: line})
			i = j
		default:
			matched := false
			if i+1 < n {
				two := src[i : i+2]
				switch two {
				case "==", "!=", "<=", ">=", "&&", "||":
					toks = append(toks, Token{kind: two, line: line})
					i += 2
					matched = true
				}
			}
			if !matched {
				if strings.IndexByte("+-*/%<>=!()[]{},;", c) >= 0 {
					toks = append(toks, Token{kind: string(c), line: line})
				} else {
					toks = append(toks, Token{kind: "INVALID", line: line})
				}
				i++
			}
		}
	}
	lastLine := 1
	if len(toks) > 0 {
		lastLine = toks[len(toks)-1].line
	}
	toks = append(toks, Token{kind: "EOF", line: lastLine})
	return toks
}

// ---------- AST ----------

type Expr interface{}
type Stmt interface{}

type IntLit struct{ val int64 }
type VarRef struct {
	name string
	line int
}
type Unary struct {
	op   string
	x    Expr
	line int
}
type Binary struct {
	op   string
	l, r Expr
	line int
}
type IndexE struct {
	base Expr
	idx  Expr
	line int
}
type CallE struct {
	name string
	args []Expr
	line int
}
type ArrayLit struct{ elems []Expr }
type ArrayNew struct {
	e    Expr
	line int
}
type LenE struct {
	e    Expr
	line int
}

type LetS struct {
	name string
	e    Expr
}
type AssignS struct {
	name     string
	nameLine int
	idxs     []Expr
	lines    []int
	e        Expr
}
type ExprS struct{ e Expr }
type PrintS struct{ e Expr }
type IfS struct {
	line int
	cond Expr
	then *BlockS
	els  Stmt
}
type WhileS struct {
	line int
	cond Expr
	body *BlockS
}
type BreakS struct{}
type ContinueS struct{}
type ReturnS struct{ e Expr }
type BlockS struct{ stmts []Stmt }

type FuncDef struct {
	params []string
	body   *BlockS
}

type Program struct {
	stmts []Stmt
	funcs map[string]*FuncDef
}

// ---------- Parser ----------

type syntaxErr struct{ line int }

type parser struct {
	toks      []Token
	pos       int
	funcNames map[string]bool
	funcs     map[string]*FuncDef
	blocks    []map[string]bool
	inFunc    bool
	loopDepth int
}

func (p *parser) peek() Token { return p.toks[p.pos] }

func (p *parser) advance() Token {
	t := p.toks[p.pos]
	if t.kind != "EOF" {
		p.pos++
	}
	return t
}

func fail(t Token) {
	panic(syntaxErr{t.line})
}

func (p *parser) expect(kind string) {
	t := p.peek()
	if t.kind != kind {
		fail(t)
	}
	p.advance()
}

func parseProgram(toks []Token) (prog *Program, se *syntaxErr) {
	p := &parser{
		toks:      toks,
		funcNames: map[string]bool{},
		funcs:     map[string]*FuncDef{},
		blocks:    []map[string]bool{{}},
	}
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(syntaxErr); ok {
				se = &e
				return
			}
			panic(r)
		}
	}()
	prog = &Program{funcs: p.funcs}
	for p.peek().kind != "EOF" {
		if p.peek().kind == "fn" {
			p.parseFunc()
		} else {
			prog.stmts = append(prog.stmts, p.parseStmt())
		}
	}
	return prog, nil
}

func (p *parser) parseFunc() {
	p.advance() // fn
	nt := p.peek()
	if nt.kind != "IDENT" {
		fail(nt)
	}
	p.advance()
	name := nt.text
	if p.funcNames[name] {
		fail(nt)
	}
	p.funcNames[name] = true
	p.expect("(")
	var params []string
	pm := map[string]bool{}
	if p.peek().kind != ")" {
		for {
			t := p.peek()
			if t.kind != "IDENT" {
				fail(t)
			}
			p.advance()
			if pm[t.text] {
				fail(t)
			}
			pm[t.text] = true
			params = append(params, t.text)
			if p.peek().kind == "," {
				p.advance()
				continue
			}
			break
		}
	}
	p.expect(")")
	p.inFunc = true
	p.loopDepth = 0
	body := p.parseBlockWith(pm)
	p.inFunc = false
	p.loopDepth = 0
	p.funcs[name] = &FuncDef{params: params, body: body}
}

func (p *parser) parseBlockWith(m map[string]bool) *BlockS {
	p.expect("{")
	p.blocks = append(p.blocks, m)
	var stmts []Stmt
	for p.peek().kind != "}" {
		stmts = append(stmts, p.parseStmt())
	}
	p.advance() // }
	p.blocks = p.blocks[:len(p.blocks)-1]
	return &BlockS{stmts: stmts}
}

func (p *parser) parseBlock() *BlockS {
	return p.parseBlockWith(map[string]bool{})
}

func (p *parser) parseIf() *IfS {
	t := p.advance()
	p.expect("(")
	c := p.parseExpr()
	p.expect(")")
	then := p.parseBlock()
	s := &IfS{line: t.line, cond: c, then: then}
	if p.peek().kind == "else" {
		p.advance()
		if p.peek().kind == "if" {
			s.els = p.parseIf()
		} else {
			s.els = p.parseBlock()
		}
	}
	return s
}

func isChain(e Expr) bool {
	for {
		switch x := e.(type) {
		case *VarRef:
			return true
		case *IndexE:
			e = x.base
		default:
			return false
		}
	}
}

func (p *parser) parseStmt() Stmt {
	t := p.peek()
	switch t.kind {
	case "let":
		p.advance()
		nt := p.peek()
		if nt.kind != "IDENT" {
			fail(nt)
		}
		p.advance()
		m := p.blocks[len(p.blocks)-1]
		if m[nt.text] {
			fail(nt)
		}
		m[nt.text] = true
		p.expect("=")
		e := p.parseExpr()
		p.expect(";")
		return &LetS{name: nt.text, e: e}
	case "print":
		p.advance()
		e := p.parseExpr()
		p.expect(";")
		return &PrintS{e: e}
	case "if":
		return p.parseIf()
	case "while":
		p.advance()
		p.expect("(")
		c := p.parseExpr()
		p.expect(")")
		p.loopDepth++
		body := p.parseBlock()
		p.loopDepth--
		return &WhileS{line: t.line, cond: c, body: body}
	case "break":
		if p.loopDepth == 0 {
			fail(t)
		}
		p.advance()
		p.expect(";")
		return &BreakS{}
	case "continue":
		if p.loopDepth == 0 {
			fail(t)
		}
		p.advance()
		p.expect(";")
		return &ContinueS{}
	case "return":
		if !p.inFunc {
			fail(t)
		}
		p.advance()
		if p.peek().kind == ";" {
			p.advance()
			return &ReturnS{e: nil}
		}
		e := p.parseExpr()
		p.expect(";")
		return &ReturnS{e: e}
	case "{":
		return p.parseBlock()
	}
	// expression statement or assignment
	first := p.peek()
	e := p.parseExpr()
	if p.peek().kind == "=" {
		eq := p.peek()
		if first.kind != "IDENT" || !isChain(e) {
			fail(eq)
		}
		p.advance()
		rhs := p.parseExpr()
		p.expect(";")
		var idxs []Expr
		var lines []int
		cur := e
		for {
			ie, ok := cur.(*IndexE)
			if !ok {
				break
			}
			idxs = append(idxs, ie.idx)
			lines = append(lines, ie.line)
			cur = ie.base
		}
		for i, j := 0, len(idxs)-1; i < j; i, j = i+1, j-1 {
			idxs[i], idxs[j] = idxs[j], idxs[i]
			lines[i], lines[j] = lines[j], lines[i]
		}
		vr := cur.(*VarRef)
		return &AssignS{name: vr.name, nameLine: vr.line, idxs: idxs, lines: lines, e: rhs}
	}
	p.expect(";")
	return &ExprS{e: e}
}

func (p *parser) parseExpr() Expr {
	l := p.parseAnd()
	for p.peek().kind == "||" {
		t := p.advance()
		r := p.parseAnd()
		l = &Binary{op: "||", l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) parseAnd() Expr {
	l := p.parseEq()
	for p.peek().kind == "&&" {
		t := p.advance()
		r := p.parseEq()
		l = &Binary{op: "&&", l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) parseEq() Expr {
	l := p.parseRel()
	k := p.peek().kind
	if k == "==" || k == "!=" {
		t := p.advance()
		r := p.parseRel()
		l = &Binary{op: t.kind, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) parseRel() Expr {
	l := p.parseSum()
	k := p.peek().kind
	if k == "<" || k == "<=" || k == ">" || k == ">=" {
		t := p.advance()
		r := p.parseSum()
		l = &Binary{op: t.kind, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) parseSum() Expr {
	l := p.parseProduct()
	for p.peek().kind == "+" || p.peek().kind == "-" {
		t := p.advance()
		r := p.parseProduct()
		l = &Binary{op: t.kind, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) parseProduct() Expr {
	l := p.parseUnary()
	for p.peek().kind == "*" || p.peek().kind == "/" || p.peek().kind == "%" {
		t := p.advance()
		r := p.parseUnary()
		l = &Binary{op: t.kind, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) parseUnary() Expr {
	if p.peek().kind == "-" || p.peek().kind == "!" {
		t := p.advance()
		x := p.parseUnary()
		return &Unary{op: t.kind, x: x, line: t.line}
	}
	return p.parsePostfix()
}

func (p *parser) parsePostfix() Expr {
	e := p.parsePrimary()
	for p.peek().kind == "[" {
		t := p.advance()
		idx := p.parseExpr()
		p.expect("]")
		e = &IndexE{base: e, idx: idx, line: t.line}
	}
	return e
}

func (p *parser) parseArgs(close string) []Expr {
	var args []Expr
	if p.peek().kind == close {
		return args
	}
	for {
		args = append(args, p.parseExpr())
		if p.peek().kind == "," {
			p.advance()
			continue
		}
		break
	}
	return args
}

func (p *parser) parsePrimary() Expr {
	t := p.peek()
	switch t.kind {
	case "INT":
		p.advance()
		return &IntLit{val: t.ival}
	case "IDENT":
		p.advance()
		if p.peek().kind == "(" {
			p.advance()
			args := p.parseArgs(")")
			p.expect(")")
			return &CallE{name: t.text, args: args, line: t.line}
		}
		return &VarRef{name: t.text, line: t.line}
	case "array":
		p.advance()
		p.expect("(")
		e := p.parseExpr()
		p.expect(")")
		return &ArrayNew{e: e, line: t.line}
	case "len":
		p.advance()
		p.expect("(")
		e := p.parseExpr()
		p.expect(")")
		return &LenE{e: e, line: t.line}
	case "(":
		p.advance()
		e := p.parseExpr()
		p.expect(")")
		return e
	case "[":
		p.advance()
		args := p.parseArgs("]")
		p.expect("]")
		return &ArrayLit{elems: args}
	}
	fail(t)
	return nil
}

// ---------- Interpreter ----------

type Value interface{}

type Arr struct{ elems []Value }

type rtError struct {
	line int
	kind string
}

func throw(line int, kind string) {
	panic(&rtError{line: line, kind: kind})
}

type Scope struct {
	vars   map[string]Value
	parent *Scope
}

func findScope(sc *Scope, name string) *Scope {
	for s := sc; s != nil; s = s.parent {
		if _, ok := s.vars[name]; ok {
			return s
		}
	}
	return nil
}

type ctl int

const (
	cNone ctl = iota
	cBreak
	cContinue
	cReturn
)

type Interp struct {
	funcs map[string]*FuncDef
	depth int
	out   *bufio.Writer
}

func b2i(b bool) Value {
	if b {
		return int64(1)
	}
	return int64(0)
}

func indexGet(base Value, idx Value, line int) Value {
	a, ok := base.(*Arr)
	if !ok {
		throw(line, "type error")
	}
	i, ok := idx.(int64)
	if !ok {
		throw(line, "type error")
	}
	if i < 0 || i >= int64(len(a.elems)) {
		throw(line, "index out of range")
	}
	return a.elems[i]
}

func (it *Interp) eval(e Expr, sc *Scope) Value {
	switch e := e.(type) {
	case *IntLit:
		return e.val
	case *VarRef:
		s := findScope(sc, e.name)
		if s == nil {
			throw(e.line, "undefined variable")
		}
		return s.vars[e.name]
	case *Unary:
		x := it.eval(e.x, sc)
		i, ok := x.(int64)
		if !ok {
			throw(e.line, "type error")
		}
		if e.op == "!" {
			return b2i(i == 0)
		}
		if i == math.MinInt64 {
			throw(e.line, "overflow")
		}
		return -i
	case *Binary:
		if e.op == "&&" {
			l := it.eval(e.l, sc)
			li, ok := l.(int64)
			if !ok {
				throw(e.line, "type error")
			}
			if li == 0 {
				return int64(0)
			}
			r := it.eval(e.r, sc)
			ri, ok := r.(int64)
			if !ok {
				throw(e.line, "type error")
			}
			return b2i(ri != 0)
		}
		if e.op == "||" {
			l := it.eval(e.l, sc)
			li, ok := l.(int64)
			if !ok {
				throw(e.line, "type error")
			}
			if li != 0 {
				return int64(1)
			}
			r := it.eval(e.r, sc)
			ri, ok := r.(int64)
			if !ok {
				throw(e.line, "type error")
			}
			return b2i(ri != 0)
		}
		l := it.eval(e.l, sc)
		r := it.eval(e.r, sc)
		if e.op == "==" || e.op == "!=" {
			var eq bool
			li, lok := l.(int64)
			ri, rok := r.(int64)
			if lok && rok {
				eq = li == ri
			} else {
				la, lar := l.(*Arr)
				ra, rar := r.(*Arr)
				if lar && rar {
					eq = la == ra
				} else {
					throw(e.line, "type error")
				}
			}
			if e.op == "!=" {
				eq = !eq
			}
			return b2i(eq)
		}
		li, ok1 := l.(int64)
		ri, ok2 := r.(int64)
		if !ok1 || !ok2 {
			throw(e.line, "type error")
		}
		switch e.op {
		case "+":
			s := li + ri
			if (li >= 0) == (ri >= 0) && (s >= 0) != (li >= 0) {
				throw(e.line, "overflow")
			}
			return s
		case "-":
			s := li - ri
			if (li >= 0) != (ri >= 0) && (s >= 0) != (li >= 0) {
				throw(e.line, "overflow")
			}
			return s
		case "*":
			if li == 0 || ri == 0 {
				return int64(0)
			}
			if (li == -1 && ri == math.MinInt64) || (ri == -1 && li == math.MinInt64) {
				throw(e.line, "overflow")
			}
			s := li * ri
			if s/ri != li {
				throw(e.line, "overflow")
			}
			return s
		case "/":
			if ri == 0 {
				throw(e.line, "division by zero")
			}
			if li == math.MinInt64 && ri == -1 {
				throw(e.line, "overflow")
			}
			return li / ri
		case "%":
			if ri == 0 {
				throw(e.line, "division by zero")
			}
			if ri == -1 {
				return int64(0)
			}
			return li % ri
		case "<":
			return b2i(li < ri)
		case "<=":
			return b2i(li <= ri)
		case ">":
			return b2i(li > ri)
		case ">=":
			return b2i(li >= ri)
		}
		throw(e.line, "type error")
		return nil
	case *IndexE:
		base := it.eval(e.base, sc)
		idx := it.eval(e.idx, sc)
		return indexGet(base, idx, e.line)
	case *CallE:
		f, ok := it.funcs[e.name]
		if !ok {
			throw(e.line, "undefined function")
		}
		if len(e.args) != len(f.params) {
			throw(e.line, "wrong argument count")
		}
		vals := make([]Value, len(e.args))
		for i, a := range e.args {
			vals[i] = it.eval(a, sc)
		}
		if it.depth >= 1000 {
			throw(e.line, "stack overflow")
		}
		vars := make(map[string]Value, len(f.params))
		for i, pn := range f.params {
			vars[pn] = vals[i]
		}
		it.depth++
		c, v := it.execStmts(f.body.stmts, &Scope{vars: vars})
		it.depth--
		if c == cReturn {
			return v
		}
		return int64(0)
	case *ArrayLit:
		elems := make([]Value, len(e.elems))
		for i, x := range e.elems {
			elems[i] = it.eval(x, sc)
		}
		return &Arr{elems: elems}
	case *ArrayNew:
		v := it.eval(e.e, sc)
		n, ok := v.(int64)
		if !ok {
			throw(e.line, "type error")
		}
		if n < 0 {
			throw(e.line, "negative size")
		}
		elems := make([]Value, n)
		for i := range elems {
			elems[i] = int64(0)
		}
		return &Arr{elems: elems}
	case *LenE:
		v := it.eval(e.e, sc)
		a, ok := v.(*Arr)
		if !ok {
			throw(e.line, "type error")
		}
		return int64(len(a.elems))
	}
	return nil
}

func (it *Interp) execStmts(stmts []Stmt, sc *Scope) (ctl, Value) {
	for _, s := range stmts {
		c, v := it.exec(s, sc)
		if c != cNone {
			return c, v
		}
	}
	return cNone, nil
}

func (it *Interp) exec(s Stmt, sc *Scope) (ctl, Value) {
	switch s := s.(type) {
	case *LetS:
		v := it.eval(s.e, sc)
		if sc.vars == nil {
			sc.vars = map[string]Value{}
		}
		sc.vars[s.name] = v
		return cNone, nil
	case *AssignS:
		holder := findScope(sc, s.name)
		if holder == nil {
			throw(s.nameLine, "undefined variable")
		}
		if len(s.idxs) == 0 {
			v := it.eval(s.e, sc)
			holder.vars[s.name] = v
			return cNone, nil
		}
		cur := holder.vars[s.name]
		k := len(s.idxs)
		for j := 0; j < k-1; j++ {
			iv := it.eval(s.idxs[j], sc)
			cur = indexGet(cur, iv, s.lines[j])
		}
		ik := it.eval(s.idxs[k-1], sc)
		v := it.eval(s.e, sc)
		line := s.lines[k-1]
		arr, ok := cur.(*Arr)
		if !ok {
			throw(line, "type error")
		}
		idx, ok := ik.(int64)
		if !ok {
			throw(line, "type error")
		}
		if idx < 0 || idx >= int64(len(arr.elems)) {
			throw(line, "index out of range")
		}
		arr.elems[idx] = v
		return cNone, nil
	case *ExprS:
		it.eval(s.e, sc)
		return cNone, nil
	case *PrintS:
		v := it.eval(s.e, sc)
		var sb strings.Builder
		writeVal(&sb, v, map[*Arr]bool{})
		sb.WriteByte('\n')
		it.out.WriteString(sb.String())
		return cNone, nil
	case *IfS:
		c := it.eval(s.cond, sc)
		i, ok := c.(int64)
		if !ok {
			throw(s.line, "type error")
		}
		if i != 0 {
			return it.exec(s.then, sc)
		}
		if s.els != nil {
			return it.exec(s.els, sc)
		}
		return cNone, nil
	case *WhileS:
		for {
			c := it.eval(s.cond, sc)
			i, ok := c.(int64)
			if !ok {
				throw(s.line, "type error")
			}
			if i == 0 {
				break
			}
			r, v := it.exec(s.body, sc)
			if r == cBreak {
				break
			}
			if r == cReturn {
				return r, v
			}
		}
		return cNone, nil
	case *BreakS:
		return cBreak, nil
	case *ContinueS:
		return cContinue, nil
	case *ReturnS:
		if s.e == nil {
			return cReturn, int64(0)
		}
		v := it.eval(s.e, sc)
		return cReturn, v
	case *BlockS:
		return it.execStmts(s.stmts, &Scope{parent: sc})
	}
	return cNone, nil
}

func writeVal(sb *strings.Builder, v Value, active map[*Arr]bool) {
	switch x := v.(type) {
	case int64:
		sb.WriteString(strconv.FormatInt(x, 10))
	case *Arr:
		if active[x] {
			sb.WriteString("[...]")
			return
		}
		active[x] = true
		sb.WriteByte('[')
		for i, e := range x.elems {
			if i > 0 {
				sb.WriteString(", ")
			}
			writeVal(sb, e, active)
		}
		sb.WriteByte(']')
		delete(active, x)
	}
}

func (it *Interp) runProtected(prog *Program) {
	defer func() {
		if r := recover(); r != nil {
			if re, ok := r.(*rtError); ok {
				fmt.Fprintf(it.out, "RUNTIME ERROR line %d: %s\n", re.line, re.kind)
				return
			}
			panic(r)
		}
	}()
	g := &Scope{vars: map[string]Value{}}
	it.execStmts(prog.stmts, g)
}

func main() {
	src, _ := io.ReadAll(os.Stdin)
	toks := lex(string(src))
	prog, se := parseProgram(toks)
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	if se != nil {
		fmt.Fprintf(out, "SYNTAX ERROR line %d\n", se.line)
		out.Flush()
		return
	}
	it := &Interp{funcs: prog.funcs, out: out}
	it.runProtected(prog)
	out.Flush()
}
```