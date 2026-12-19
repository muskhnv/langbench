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

const (
	tEOF = iota
	tInt
	tIdent
	tKw
	tOp
	tErr
)

type Tok struct {
	kind int
	text string
	val  int64
	line int
}

var keywords = map[string]bool{
	"fn": true, "let": true, "if": true, "else": true, "while": true,
	"break": true, "continue": true, "return": true, "print": true,
	"array": true, "len": true,
}

func isDigit(c byte) bool  { return c >= '0' && c <= '9' }
func isLetter(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') }

func lex(src []byte) []Tok {
	var toks []Tok
	n := len(src)
	line := 1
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
			var v int64
			bad := false
			for j < n && isDigit(src[j]) {
				d := int64(src[j] - '0')
				if !bad {
					if v > (math.MaxInt64-d)/10 {
						bad = true
					} else {
						v = v*10 + d
					}
				}
				j++
			}
			if bad {
				toks = append(toks, Tok{kind: tErr, line: line})
			} else {
				toks = append(toks, Tok{kind: tInt, val: v, line: line})
			}
			i = j
		case isLetter(c) || c == '_':
			j := i
			for j < n && (isLetter(src[j]) || isDigit(src[j]) || src[j] == '_') {
				j++
			}
			w := string(src[i:j])
			k := tIdent
			if keywords[w] {
				k = tKw
			}
			toks = append(toks, Tok{kind: k, text: w, line: line})
			i = j
		default:
			if i+1 < n {
				two := string(src[i : i+2])
				switch two {
				case "==", "!=", "<=", ">=", "&&", "||":
					toks = append(toks, Tok{kind: tOp, text: two, line: line})
					i += 2
					continue
				}
			}
			if strings.IndexByte("+-*/%<>!=()[]{},;", c) >= 0 {
				toks = append(toks, Tok{kind: tOp, text: string(c), line: line})
			} else {
				toks = append(toks, Tok{kind: tErr, line: line})
			}
			i++
		}
	}
	lastLine := 1
	if len(toks) > 0 {
		lastLine = toks[len(toks)-1].line
	}
	toks = append(toks, Tok{kind: tEOF, line: lastLine})
	return toks
}

// ---------- AST ----------

type IntLit struct{ v int64 }
type Paren struct{ e any }
type VarRef struct {
	name string
	line int
}
type Unary struct {
	op   string
	e    any
	line int
}
type Binary struct {
	op   string
	l, r any
	line int
}
type Index struct {
	base, idx any
	line      int
}
type ArrayLit struct{ elems []any }
type ArrayNew struct {
	e    any
	line int
}
type LenE struct {
	e    any
	line int
}
type Call struct {
	name string
	args []any
	line int
}

type LetS struct {
	name string
	e    any
}
type AssignS struct {
	name     string
	nameLine int
	idx      []any
	lines    []int
	e        any
}
type ExprS struct{ e any }
type PrintS struct{ e any }
type IfS struct {
	cond any
	line int
	then []any
	els  any
}
type WhileS struct {
	cond any
	line int
	body []any
}
type BreakS struct{}
type ContinueS struct{}
type ReturnS struct{ e any }
type BlockS struct{ body []any }

type FuncDef struct {
	name   string
	params []string
	body   []any
}

// ---------- Parser ----------

type synErr struct{ line int }

type parser struct {
	toks      []Tok
	pos       int
	funcs     map[string]bool
	loopDepth int
	inFunc    bool
	declared  map[string]bool
	defs      []*FuncDef
	top       []any
}

func (p *parser) cur() Tok { return p.toks[p.pos] }

func (p *parser) fail() {
	panic(synErr{p.toks[p.pos].line})
}

func (p *parser) isOp(s string) bool {
	t := &p.toks[p.pos]
	return t.kind == tOp && t.text == s
}

func (p *parser) isKw(s string) bool {
	t := &p.toks[p.pos]
	return t.kind == tKw && t.text == s
}

func (p *parser) advance() {
	if p.toks[p.pos].kind != tEOF {
		p.pos++
	}
}

func (p *parser) expectOp(s string) {
	if !p.isOp(s) {
		p.fail()
	}
	p.advance()
}

func parseProgram(toks []Tok) (ok bool, errLine int, p *parser) {
	p = &parser{
		toks:     toks,
		funcs:    map[string]bool{},
		declared: map[string]bool{},
	}
	defer func() {
		if r := recover(); r != nil {
			se, isSyn := r.(synErr)
			if !isSyn {
				panic(r)
			}
			ok = false
			errLine = se.line
		}
	}()
	for p.cur().kind != tEOF {
		if p.isKw("fn") {
			p.funcdef()
		} else {
			p.top = append(p.top, p.statement())
		}
	}
	ok = true
	return
}

func (p *parser) funcdef() {
	p.advance() // fn
	nt := p.cur()
	if nt.kind != tIdent || p.funcs[nt.text] {
		p.fail()
	}
	p.funcs[nt.text] = true
	p.advance()
	p.expectOp("(")
	pset := map[string]bool{}
	var params []string
	if p.cur().kind == tIdent {
		for {
			t := p.cur()
			if pset[t.text] {
				p.fail()
			}
			pset[t.text] = true
			params = append(params, t.text)
			p.advance()
			if !p.isOp(",") {
				break
			}
			p.advance()
			if p.cur().kind != tIdent {
				p.fail()
			}
		}
	}
	p.expectOp(")")
	savedLoop, savedFn := p.loopDepth, p.inFunc
	p.loopDepth = 0
	p.inFunc = true
	body := p.block(pset)
	p.loopDepth, p.inFunc = savedLoop, savedFn
	p.defs = append(p.defs, &FuncDef{name: nt.text, params: params, body: body})
}

func (p *parser) block(pre map[string]bool) []any {
	p.expectOp("{")
	saved := p.declared
	if pre == nil {
		pre = map[string]bool{}
	}
	p.declared = pre
	body := []any{}
	for !p.isOp("}") {
		body = append(body, p.statement())
	}
	p.advance()
	p.declared = saved
	return body
}

func (p *parser) ifstmt() any {
	t := p.cur()
	p.advance()
	p.expectOp("(")
	cond := p.expr()
	p.expectOp(")")
	then := p.block(nil)
	var els any
	if p.isKw("else") {
		p.advance()
		if p.isKw("if") {
			els = p.ifstmt()
		} else {
			els = &BlockS{body: p.block(nil)}
		}
	}
	return &IfS{cond: cond, line: t.line, then: then, els: els}
}

func (p *parser) target(e any) (string, int, []any, []int) {
	var idx []any
	var lines []int
	for {
		switch x := e.(type) {
		case *Index:
			idx = append(idx, x.idx)
			lines = append(lines, x.line)
			e = x.base
		case *VarRef:
			for i, j := 0, len(idx)-1; i < j; i, j = i+1, j-1 {
				idx[i], idx[j] = idx[j], idx[i]
				lines[i], lines[j] = lines[j], lines[i]
			}
			return x.name, x.line, idx, lines
		default:
			p.fail()
		}
	}
}

func (p *parser) statement() any {
	t := p.cur()
	if t.kind == tKw {
		switch t.text {
		case "let":
			p.advance()
			nt := p.cur()
			if nt.kind != tIdent || p.declared[nt.text] {
				p.fail()
			}
			p.declared[nt.text] = true
			p.advance()
			p.expectOp("=")
			e := p.expr()
			p.expectOp(";")
			return &LetS{name: nt.text, e: e}
		case "print":
			p.advance()
			e := p.expr()
			p.expectOp(";")
			return &PrintS{e: e}
		case "if":
			return p.ifstmt()
		case "while":
			p.advance()
			p.expectOp("(")
			cond := p.expr()
			p.expectOp(")")
			p.loopDepth++
			body := p.block(nil)
			p.loopDepth--
			return &WhileS{cond: cond, line: t.line, body: body}
		case "break":
			if p.loopDepth == 0 {
				p.fail()
			}
			p.advance()
			p.expectOp(";")
			return &BreakS{}
		case "continue":
			if p.loopDepth == 0 {
				p.fail()
			}
			p.advance()
			p.expectOp(";")
			return &ContinueS{}
		case "return":
			if !p.inFunc {
				p.fail()
			}
			p.advance()
			if p.isOp(";") {
				p.advance()
				return &ReturnS{}
			}
			e := p.expr()
			p.expectOp(";")
			return &ReturnS{e: e}
		}
	} else if t.kind == tOp && t.text == "{" {
		return &BlockS{body: p.block(nil)}
	}
	e := p.expr()
	if p.isOp("=") {
		name, nline, idx, lines := p.target(e)
		p.advance()
		rhs := p.expr()
		p.expectOp(";")
		return &AssignS{name: name, nameLine: nline, idx: idx, lines: lines, e: rhs}
	}
	p.expectOp(";")
	return &ExprS{e: e}
}

func (p *parser) expr() any {
	l := p.and()
	for p.isOp("||") {
		t := p.cur()
		p.advance()
		r := p.and()
		l = &Binary{op: "||", l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) and() any {
	l := p.equality()
	for p.isOp("&&") {
		t := p.cur()
		p.advance()
		r := p.equality()
		l = &Binary{op: "&&", l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) equality() any {
	l := p.relation()
	if p.isOp("==") || p.isOp("!=") {
		t := p.cur()
		p.advance()
		r := p.relation()
		l = &Binary{op: t.text, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) relation() any {
	l := p.sum()
	if p.isOp("<") || p.isOp("<=") || p.isOp(">") || p.isOp(">=") {
		t := p.cur()
		p.advance()
		r := p.sum()
		l = &Binary{op: t.text, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) sum() any {
	l := p.product()
	for p.isOp("+") || p.isOp("-") {
		t := p.cur()
		p.advance()
		r := p.product()
		l = &Binary{op: t.text, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) product() any {
	l := p.unary()
	for p.isOp("*") || p.isOp("/") || p.isOp("%") {
		t := p.cur()
		p.advance()
		r := p.unary()
		l = &Binary{op: t.text, l: l, r: r, line: t.line}
	}
	return l
}

func (p *parser) unary() any {
	if p.isOp("-") || p.isOp("!") {
		t := p.cur()
		p.advance()
		e := p.unary()
		return &Unary{op: t.text, e: e, line: t.line}
	}
	return p.postfix()
}

func (p *parser) postfix() any {
	e := p.primary()
	for p.isOp("[") {
		t := p.cur()
		p.advance()
		idx := p.expr()
		p.expectOp("]")
		e = &Index{base: e, idx: idx, line: t.line}
	}
	return e
}

func (p *parser) args() []any {
	list := []any{p.expr()}
	for p.isOp(",") {
		p.advance()
		list = append(list, p.expr())
	}
	return list
}

func (p *parser) primary() any {
	t := p.cur()
	switch t.kind {
	case tInt:
		p.advance()
		return &IntLit{v: t.val}
	case tIdent:
		p.advance()
		if p.isOp("(") {
			p.advance()
			var args []any
			if !p.isOp(")") {
				args = p.args()
			}
			p.expectOp(")")
			return &Call{name: t.text, args: args, line: t.line}
		}
		return &VarRef{name: t.text, line: t.line}
	case tKw:
		if t.text == "array" || t.text == "len" {
			p.advance()
			p.expectOp("(")
			e := p.expr()
			p.expectOp(")")
			if t.text == "array" {
				return &ArrayNew{e: e, line: t.line}
			}
			return &LenE{e: e, line: t.line}
		}
	case tOp:
		if t.text == "(" {
			p.advance()
			e := p.expr()
			p.expectOp(")")
			return &Paren{e: e}
		}
		if t.text == "[" {
			p.advance()
			var elems []any
			if !p.isOp("]") {
				elems = p.args()
			}
			p.expectOp("]")
			return &ArrayLit{elems: elems}
		}
	}
	p.fail()
	return nil
}

// ---------- Interpreter ----------

type Value struct {
	a *Array
	n int64
}

type Array struct {
	elems []Value
}

type Scope struct {
	vars   map[string]*Value
	parent *Scope
}

type rtErr struct {
	line int
	kind string
}

func rtFail(line int, kind string) {
	panic(&rtErr{line, kind})
}

func boolV(b bool) Value {
	if b {
		return Value{n: 1}
	}
	return Value{n: 0}
}

func lookup(sc *Scope, name string) *Value {
	for s := sc; s != nil; s = s.parent {
		if v, ok := s.vars[name]; ok {
			return v
		}
	}
	return nil
}

func indexInto(b, i Value, line int) Value {
	if b.a == nil || i.a != nil {
		rtFail(line, "type error")
	}
	if i.n < 0 || i.n >= int64(len(b.a.elems)) {
		rtFail(line, "index out of range")
	}
	return b.a.elems[i.n]
}

func mulChk(a, b int64) (int64, bool) {
	if a == 0 || b == 0 {
		return 0, true
	}
	if (a == -1 && b == math.MinInt64) || (b == -1 && a == math.MinInt64) {
		return 0, false
	}
	r := a * b
	if r/b != a {
		return 0, false
	}
	return r, true
}

const (
	ctlNone = iota
	ctlBreak
	ctlContinue
	ctlReturn
)

type Interp struct {
	out   *bufio.Writer
	funcs map[string]*FuncDef
	depth int
}

func (in *Interp) binary(x *Binary, sc *Scope) Value {
	switch x.op {
	case "&&":
		l := in.eval(x.l, sc)
		if l.a != nil {
			rtFail(x.line, "type error")
		}
		if l.n == 0 {
			return Value{n: 0}
		}
		r := in.eval(x.r, sc)
		if r.a != nil {
			rtFail(x.line, "type error")
		}
		return boolV(r.n != 0)
	case "||":
		l := in.eval(x.l, sc)
		if l.a != nil {
			rtFail(x.line, "type error")
		}
		if l.n != 0 {
			return Value{n: 1}
		}
		r := in.eval(x.r, sc)
		if r.a != nil {
			rtFail(x.line, "type error")
		}
		return boolV(r.n != 0)
	}
	l := in.eval(x.l, sc)
	r := in.eval(x.r, sc)
	if x.op == "==" || x.op == "!=" {
		var eq bool
		if l.a != nil || r.a != nil {
			if l.a == nil || r.a == nil {
				rtFail(x.line, "type error")
			}
			eq = l.a == r.a
		} else {
			eq = l.n == r.n
		}
		if x.op == "!=" {
			eq = !eq
		}
		return boolV(eq)
	}
	if l.a != nil || r.a != nil {
		rtFail(x.line, "type error")
	}
	a, b := l.n, r.n
	switch x.op {
	case "+":
		s := a + b
		if (b > 0 && s < a) || (b < 0 && s > a) {
			rtFail(x.line, "overflow")
		}
		return Value{n: s}
	case "-":
		s := a - b
		if (b > 0 && s > a) || (b < 0 && s < a) {
			rtFail(x.line, "overflow")
		}
		return Value{n: s}
	case "*":
		s, ok := mulChk(a, b)
		if !ok {
			rtFail(x.line, "overflow")
		}
		return Value{n: s}
	case "/":
		if b == 0 {
			rtFail(x.line, "division by zero")
		}
		if a == math.MinInt64 && b == -1 {
			rtFail(x.line, "overflow")
		}
		return Value{n: a / b}
	case "%":
		if b == 0 {
			rtFail(x.line, "division by zero")
		}
		if b == -1 {
			return Value{n: 0}
		}
		return Value{n: a % b}
	case "<":
		return boolV(a < b)
	case "<=":
		return boolV(a <= b)
	case ">":
		return boolV(a > b)
	case ">=":
		return boolV(a >= b)
	}
	return Value{}
}

func (in *Interp) eval(e any, sc *Scope) Value {
	switch x := e.(type) {
	case *IntLit:
		return Value{n: x.v}
	case *Paren:
		return in.eval(x.e, sc)
	case *VarRef:
		v := lookup(sc, x.name)
		if v == nil {
			rtFail(x.line, "undefined variable")
		}
		return *v
	case *Unary:
		v := in.eval(x.e, sc)
		if v.a != nil {
			rtFail(x.line, "type error")
		}
		if x.op == "-" {
			if v.n == math.MinInt64 {
				rtFail(x.line, "overflow")
			}
			return Value{n: -v.n}
		}
		return boolV(v.n == 0)
	case *Binary:
		return in.binary(x, sc)
	case *Index:
		b := in.eval(x.base, sc)
		i := in.eval(x.idx, sc)
		return indexInto(b, i, x.line)
	case *ArrayLit:
		elems := make([]Value, len(x.elems))
		for i, el := range x.elems {
			elems[i] = in.eval(el, sc)
		}
		return Value{a: &Array{elems: elems}}
	case *ArrayNew:
		v := in.eval(x.e, sc)
		if v.a != nil {
			rtFail(x.line, "type error")
		}
		if v.n < 0 {
			rtFail(x.line, "negative size")
		}
		return Value{a: &Array{elems: make([]Value, v.n)}}
	case *LenE:
		v := in.eval(x.e, sc)
		if v.a == nil {
			rtFail(x.line, "type error")
		}
		return Value{n: int64(len(v.a.elems))}
	case *Call:
		return in.call(x, sc)
	}
	return Value{}
}

func (in *Interp) call(x *Call, sc *Scope) Value {
	fd := in.funcs[x.name]
	if fd == nil {
		rtFail(x.line, "undefined function")
	}
	if len(x.args) != len(fd.params) {
		rtFail(x.line, "wrong argument count")
	}
	vals := make([]Value, len(x.args))
	for i, a := range x.args {
		vals[i] = in.eval(a, sc)
	}
	if in.depth >= 1000 {
		rtFail(x.line, "stack overflow")
	}
	in.depth++
	fsc := &Scope{vars: make(map[string]*Value, len(vals))}
	for i, pn := range fd.params {
		v := vals[i]
		fsc.vars[pn] = &v
	}
	ctl, rv := in.execStmts(fd.body, fsc)
	in.depth--
	if ctl == ctlReturn {
		return rv
	}
	return Value{}
}

func (in *Interp) execStmts(stmts []any, sc *Scope) (int, Value) {
	for _, s := range stmts {
		if c, v := in.exec(s, sc); c != ctlNone {
			return c, v
		}
	}
	return ctlNone, Value{}
}

func (in *Interp) assign(x *AssignS, sc *Scope) {
	p := lookup(sc, x.name)
	if p == nil {
		rtFail(x.nameLine, "undefined variable")
	}
	if len(x.idx) == 0 {
		v := in.eval(x.e, sc)
		*p = v
		return
	}
	cur := *p
	k := len(x.idx)
	for j := 0; j < k-1; j++ {
		i := in.eval(x.idx[j], sc)
		cur = indexInto(cur, i, x.lines[j])
	}
	ik := in.eval(x.idx[k-1], sc)
	v := in.eval(x.e, sc)
	last := x.lines[k-1]
	if cur.a == nil || ik.a != nil {
		rtFail(last, "type error")
	}
	if ik.n < 0 || ik.n >= int64(len(cur.a.elems)) {
		rtFail(last, "index out of range")
	}
	cur.a.elems[ik.n] = v
}

func (in *Interp) writeVal(v Value, stack *[]*Array) {
	if v.a == nil {
		in.out.WriteString(strconv.FormatInt(v.n, 10))
		return
	}
	for _, s := range *stack {
		if s == v.a {
			in.out.WriteString("[...]")
			return
		}
	}
	*stack = append(*stack, v.a)
	in.out.WriteByte('[')
	for i, e := range v.a.elems {
		if i > 0 {
			in.out.WriteString(", ")
		}
		in.writeVal(e, stack)
	}
	in.out.WriteByte(']')
	*stack = (*stack)[:len(*stack)-1]
}

func (in *Interp) exec(s any, sc *Scope) (int, Value) {
	switch x := s.(type) {
	case *LetS:
		v := in.eval(x.e, sc)
		if sc.vars == nil {
			sc.vars = map[string]*Value{}
		}
		sc.vars[x.name] = &v
	case *AssignS:
		in.assign(x, sc)
	case *ExprS:
		in.eval(x.e, sc)
	case *PrintS:
		v := in.eval(x.e, sc)
		var st []*Array
		in.writeVal(v, &st)
		in.out.WriteByte('\n')
	case *IfS:
		c := in.eval(x.cond, sc)
		if c.a != nil {
			rtFail(x.line, "type error")
		}
		if c.n != 0 {
			return in.execStmts(x.then, &Scope{parent: sc})
		}
		if x.els != nil {
			return in.exec(x.els, sc)
		}
	case *WhileS:
		for {
			c := in.eval(x.cond, sc)
			if c.a != nil {
				rtFail(x.line, "type error")
			}
			if c.n == 0 {
				break
			}
			ctl, v := in.execStmts(x.body, &Scope{parent: sc})
			if ctl == ctlBreak {
				break
			}
			if ctl == ctlReturn {
				return ctl, v
			}
		}
	case *BreakS:
		return ctlBreak, Value{}
	case *ContinueS:
		return ctlContinue, Value{}
	case *ReturnS:
		if x.e == nil {
			return ctlReturn, Value{}
		}
		v := in.eval(x.e, sc)
		return ctlReturn, v
	case *BlockS:
		return in.execStmts(x.body, &Scope{parent: sc})
	}
	return ctlNone, Value{}
}

func (in *Interp) runTop(stmts []any) (err *rtErr) {
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(*rtErr); ok {
				err = e
				return
			}
			panic(r)
		}
	}()
	top := &Scope{}
	in.execStmts(stmts, top)
	return nil
}

func main() {
	src, _ := io.ReadAll(os.Stdin)
	toks := lex(src)
	ok, errLine, p := parseProgram(toks)
	if !ok {
		fmt.Printf("SYNTAX ERROR line %d\n", errLine)
		return
	}
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	in := &Interp{out: out, funcs: map[string]*FuncDef{}}
	for _, d := range p.defs {
		in.funcs[d.name] = d
	}
	rerr := in.runTop(p.top)
	if rerr != nil {
		fmt.Fprintf(out, "RUNTIME ERROR line %d: %s\n", rerr.line, rerr.kind)
	}
	out.Flush()
}
```