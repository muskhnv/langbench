```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

const (
	maxI64 = 1<<63 - 1
	minI64 = -1 << 63
)

const (
	tEOF = iota
	tInt
	tIdent
	tKw
	tOp
	tInvalid
)

type Tok struct {
	k    int
	s    string
	v    int64
	line int
}

var keywords = map[string]bool{
	"fn": true, "let": true, "if": true, "else": true, "while": true,
	"break": true, "continue": true, "return": true, "print": true,
	"array": true, "len": true,
}

func isDigit(c byte) bool  { return c >= '0' && c <= '9' }
func isLetter(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }

func lex(src string) []Tok {
	var toks []Tok
	line := 1
	n := len(src)
	i := 0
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
			var v int64
			bad := false
			for k := i; k < j; k++ {
				d := int64(src[k] - '0')
				if v > (maxI64-d)/10 {
					bad = true
					break
				}
				v = v*10 + d
			}
			if bad {
				toks = append(toks, Tok{k: tInvalid, line: line})
			} else {
				toks = append(toks, Tok{k: tInt, v: v, line: line})
			}
			i = j
			continue
		}
		if isLetter(c) {
			j := i
			for j < n && (isLetter(src[j]) || isDigit(src[j])) {
				j++
			}
			w := src[i:j]
			k := tIdent
			if keywords[w] {
				k = tKw
			}
			toks = append(toks, Tok{k: k, s: w, line: line})
			i = j
			continue
		}
		if i+1 < n {
			two := src[i : i+2]
			switch two {
			case "==", "!=", "<=", ">=", "&&", "||":
				toks = append(toks, Tok{k: tOp, s: two, line: line})
				i += 2
				continue
			}
		}
		if strings.IndexByte("+-*/%<>!=()[]{},;", c) >= 0 {
			toks = append(toks, Tok{k: tOp, s: string(c), line: line})
			i++
			continue
		}
		toks = append(toks, Tok{k: tInvalid, line: line})
		i++
	}
	return toks
}

// ---------- AST ----------

type Expr interface{}
type Stmt interface{}

type IntLit struct{ v int64 }
type VarRef struct {
	name string
	line int
	tok  int
}
type IndexExpr struct {
	base, idx Expr
	line      int
}
type CallExpr struct {
	name string
	args []Expr
	line int
}
type UnaryExpr struct {
	op   string
	x    Expr
	line int
}
type BinExpr struct {
	op   string
	l, r Expr
	line int
}
type AndExpr struct {
	l, r Expr
	line int
}
type OrExpr struct {
	l, r Expr
	line int
}
type ArrayLit struct{ elems []Expr }
type ArrayNew struct {
	x    Expr
	line int
}
type LenExpr struct {
	x    Expr
	line int
}

type LetStmt struct {
	name string
	e    Expr
}
type AssignVar struct {
	name string
	line int
	e    Expr
}
type IdxItem struct {
	e    Expr
	line int
}
type AssignIndex struct {
	name string
	line int
	idxs []IdxItem
	e    Expr
}
type ExprStmt struct{ e Expr }
type PrintStmt struct{ e Expr }
type IfStmt struct {
	cond Expr
	then []Stmt
	els  Stmt
	line int
}
type WhileStmt struct {
	cond Expr
	body []Stmt
	line int
}
type BreakStmt struct{}
type ContinueStmt struct{}
type ReturnStmt struct{ e Expr }
type BlockStmt struct{ body []Stmt }

type FuncDef struct {
	name   string
	params []string
	body   []Stmt
}

// ---------- Parser ----------

type synErr struct{ line int }

type parser struct {
	toks     []Tok
	p        int
	lastLine int
	funcs    map[string]*FuncDef
	cur      map[string]bool
	loop     int
	inFunc   bool
}

func isOp(t Tok, s string) bool { return t.k == tOp && t.s == s }

func (ps *parser) peek() Tok {
	if ps.p >= len(ps.toks) {
		return Tok{k: tEOF, line: ps.lastLine}
	}
	return ps.toks[ps.p]
}

func (ps *parser) fail(t Tok) {
	panic(synErr{t.line})
}

func (ps *parser) expectOp(s string) {
	t := ps.peek()
	if !isOp(t, s) {
		ps.fail(t)
	}
	ps.p++
}

func (ps *parser) parseProgram() []Stmt {
	ps.cur = map[string]bool{}
	var top []Stmt
	for ps.peek().k != tEOF {
		t := ps.peek()
		if t.k == tKw && t.s == "fn" {
			ps.parseFunc()
		} else {
			top = append(top, ps.parseStmt())
		}
	}
	return top
}

func (ps *parser) parseFunc() {
	ps.p++ // fn
	nt := ps.peek()
	if nt.k != tIdent {
		ps.fail(nt)
	}
	ps.p++
	if _, dup := ps.funcs[nt.s]; dup {
		ps.fail(nt)
	}
	ps.expectOp("(")
	var params []string
	pm := map[string]bool{}
	if ps.peek().k == tIdent {
		for {
			pt := ps.peek()
			if pt.k != tIdent {
				ps.fail(pt)
			}
			ps.p++
			if pm[pt.s] {
				ps.fail(pt)
			}
			pm[pt.s] = true
			params = append(params, pt.s)
			if isOp(ps.peek(), ",") {
				ps.p++
				continue
			}
			break
		}
	}
	ps.expectOp(")")
	fd := &FuncDef{name: nt.s, params: params}
	ps.funcs[nt.s] = fd
	savedLoop, savedIn := ps.loop, ps.inFunc
	ps.loop = 0
	ps.inFunc = true
	fd.body = ps.parseBlock(pm)
	ps.loop, ps.inFunc = savedLoop, savedIn
}

func (ps *parser) parseBlock(m map[string]bool) []Stmt {
	ps.expectOp("{")
	if m == nil {
		m = map[string]bool{}
	}
	saved := ps.cur
	ps.cur = m
	var stmts []Stmt
	for !isOp(ps.peek(), "}") {
		stmts = append(stmts, ps.parseStmt())
	}
	ps.p++
	ps.cur = saved
	return stmts
}

func (ps *parser) parseIf() Stmt {
	t := ps.peek()
	ps.p++
	ps.expectOp("(")
	cond := ps.parseExpr()
	ps.expectOp(")")
	then := ps.parseBlock(nil)
	st := &IfStmt{cond: cond, then: then, line: t.line}
	nt := ps.peek()
	if nt.k == tKw && nt.s == "else" {
		ps.p++
		nt2 := ps.peek()
		if isOp(nt2, "{") {
			st.els = &BlockStmt{ps.parseBlock(nil)}
		} else if nt2.k == tKw && nt2.s == "if" {
			st.els = ps.parseIf()
		} else {
			ps.fail(nt2)
		}
	}
	return st
}

func (ps *parser) parseExprStmt() Stmt {
	start := ps.p
	e := ps.parseExpr()
	if t := ps.peek(); isOp(t, "=") {
		ps.p++
		var chain []*IndexExpr
		cur := e
		for {
			ix, ok := cur.(*IndexExpr)
			if !ok {
				break
			}
			chain = append(chain, ix)
			cur = ix.base
		}
		vr, ok := cur.(*VarRef)
		if !ok || vr.tok != start {
			ps.fail(t)
		}
		rhs := ps.parseExpr()
		ps.expectOp(";")
		if len(chain) == 0 {
			return &AssignVar{name: vr.name, line: vr.line, e: rhs}
		}
		idxs := make([]IdxItem, len(chain))
		for i := range chain {
			ix := chain[len(chain)-1-i]
			idxs[i] = IdxItem{e: ix.idx, line: ix.line}
		}
		return &AssignIndex{name: vr.name, line: vr.line, idxs: idxs, e: rhs}
	}
	ps.expectOp(";")
	return &ExprStmt{e}
}

func (ps *parser) parseStmt() Stmt {
	t := ps.peek()
	switch t.k {
	case tKw:
		switch t.s {
		case "let":
			ps.p++
			nt := ps.peek()
			if nt.k != tIdent {
				ps.fail(nt)
			}
			ps.p++
			if ps.cur[nt.s] {
				ps.fail(nt)
			}
			ps.expectOp("=")
			e := ps.parseExpr()
			ps.expectOp(";")
			ps.cur[nt.s] = true
			return &LetStmt{name: nt.s, e: e}
		case "print":
			ps.p++
			e := ps.parseExpr()
			ps.expectOp(";")
			return &PrintStmt{e}
		case "if":
			return ps.parseIf()
		case "while":
			ps.p++
			ps.expectOp("(")
			cond := ps.parseExpr()
			ps.expectOp(")")
			ps.loop++
			body := ps.parseBlock(nil)
			ps.loop--
			return &WhileStmt{cond: cond, body: body, line: t.line}
		case "break":
			ps.p++
			if ps.loop == 0 {
				ps.fail(t)
			}
			ps.expectOp(";")
			return &BreakStmt{}
		case "continue":
			ps.p++
			if ps.loop == 0 {
				ps.fail(t)
			}
			ps.expectOp(";")
			return &ContinueStmt{}
		case "return":
			ps.p++
			if !ps.inFunc {
				ps.fail(t)
			}
			if isOp(ps.peek(), ";") {
				ps.p++
				return &ReturnStmt{nil}
			}
			e := ps.parseExpr()
			ps.expectOp(";")
			return &ReturnStmt{e}
		case "array", "len":
			return ps.parseExprStmt()
		}
	case tOp:
		switch t.s {
		case "{":
			return &BlockStmt{ps.parseBlock(nil)}
		case "-", "!", "(", "[":
			return ps.parseExprStmt()
		}
	case tInt, tIdent:
		return ps.parseExprStmt()
	}
	ps.fail(t)
	return nil
}

func (ps *parser) parseExpr() Expr {
	l := ps.parseAnd()
	for isOp(ps.peek(), "||") {
		t := ps.peek()
		ps.p++
		r := ps.parseAnd()
		l = &OrExpr{l: l, r: r, line: t.line}
	}
	return l
}

func (ps *parser) parseAnd() Expr {
	l := ps.parseEq()
	for isOp(ps.peek(), "&&") {
		t := ps.peek()
		ps.p++
		r := ps.parseEq()
		l = &AndExpr{l: l, r: r, line: t.line}
	}
	return l
}

func (ps *parser) parseEq() Expr {
	l := ps.parseRel()
	t := ps.peek()
	if isOp(t, "==") || isOp(t, "!=") {
		ps.p++
		r := ps.parseRel()
		return &BinExpr{op: t.s, l: l, r: r, line: t.line}
	}
	return l
}

func (ps *parser) parseRel() Expr {
	l := ps.parseSum()
	t := ps.peek()
	if isOp(t, "<") || isOp(t, "<=") || isOp(t, ">") || isOp(t, ">=") {
		ps.p++
		r := ps.parseSum()
		return &BinExpr{op: t.s, l: l, r: r, line: t.line}
	}
	return l
}

func (ps *parser) parseSum() Expr {
	l := ps.parseProduct()
	for {
		t := ps.peek()
		if !(isOp(t, "+") || isOp(t, "-")) {
			break
		}
		ps.p++
		r := ps.parseProduct()
		l = &BinExpr{op: t.s, l: l, r: r, line: t.line}
	}
	return l
}

func (ps *parser) parseProduct() Expr {
	l := ps.parseUnary()
	for {
		t := ps.peek()
		if !(isOp(t, "*") || isOp(t, "/") || isOp(t, "%")) {
			break
		}
		ps.p++
		r := ps.parseUnary()
		l = &BinExpr{op: t.s, l: l, r: r, line: t.line}
	}
	return l
}

func (ps *parser) parseUnary() Expr {
	t := ps.peek()
	if isOp(t, "-") || isOp(t, "!") {
		ps.p++
		x := ps.parseUnary()
		return &UnaryExpr{op: t.s, x: x, line: t.line}
	}
	return ps.parsePostfix()
}

func (ps *parser) parsePostfix() Expr {
	e := ps.parsePrimary()
	for isOp(ps.peek(), "[") {
		t := ps.peek()
		ps.p++
		idx := ps.parseExpr()
		ps.expectOp("]")
		e = &IndexExpr{base: e, idx: idx, line: t.line}
	}
	return e
}

func (ps *parser) parseArgs() []Expr {
	var args []Expr
	args = append(args, ps.parseExpr())
	for isOp(ps.peek(), ",") {
		ps.p++
		args = append(args, ps.parseExpr())
	}
	return args
}

func (ps *parser) parsePrimary() Expr {
	t := ps.peek()
	switch t.k {
	case tInt:
		ps.p++
		return &IntLit{t.v}
	case tIdent:
		idx := ps.p
		ps.p++
		if isOp(ps.peek(), "(") {
			ps.p++
			var args []Expr
			if !isOp(ps.peek(), ")") {
				args = ps.parseArgs()
			}
			ps.expectOp(")")
			return &CallExpr{name: t.s, args: args, line: t.line}
		}
		return &VarRef{name: t.s, line: t.line, tok: idx}
	case tKw:
		switch t.s {
		case "array":
			ps.p++
			ps.expectOp("(")
			x := ps.parseExpr()
			ps.expectOp(")")
			return &ArrayNew{x: x, line: t.line}
		case "len":
			ps.p++
			ps.expectOp("(")
			x := ps.parseExpr()
			ps.expectOp(")")
			return &LenExpr{x: x, line: t.line}
		}
	case tOp:
		switch t.s {
		case "(":
			ps.p++
			e := ps.parseExpr()
			ps.expectOp(")")
			return e
		case "[":
			ps.p++
			var el []Expr
			if !isOp(ps.peek(), "]") {
				el = ps.parseArgs()
			}
			ps.expectOp("]")
			return &ArrayLit{elems: el}
		}
	}
	ps.fail(t)
	return nil
}

type Program struct {
	funcs map[string]*FuncDef
	top   []Stmt
}

func parseAll(toks []Tok) (prog *Program, errLine int, ok bool) {
	ps := &parser{toks: toks, funcs: map[string]*FuncDef{}}
	if len(toks) > 0 {
		ps.lastLine = toks[len(toks)-1].line
	}
	defer func() {
		if r := recover(); r != nil {
			se, isSe := r.(synErr)
			if !isSe {
				panic(r)
			}
			prog = nil
			errLine = se.line
			ok = false
		}
	}()
	top := ps.parseProgram()
	return &Program{funcs: ps.funcs, top: top}, 0, true
}

// ---------- Runtime ----------

type Value struct {
	a *Array
	n int64
}

type Array struct {
	el []Value
}

type RtErr struct {
	line int
	kind string
}

func rt(line int, kind string) {
	panic(RtErr{line, kind})
}

type binding struct {
	name string
	v    *Value
}

type Scope struct {
	vars   []binding
	parent *Scope
}

func (s *Scope) lookup(name string) *Value {
	for sc := s; sc != nil; sc = sc.parent {
		for i := len(sc.vars) - 1; i >= 0; i-- {
			if sc.vars[i].name == name {
				return sc.vars[i].v
			}
		}
	}
	return nil
}

var funcs map[string]*FuncDef
var depth int
var out *bufio.Writer

const (
	ctlNone = iota
	ctlBreak
	ctlCont
	ctlRet
)

func boolV(b bool) Value {
	if b {
		return Value{n: 1}
	}
	return Value{n: 0}
}

func indexGet(a, i Value, line int) Value {
	if a.a == nil || i.a != nil {
		rt(line, "type error")
	}
	if i.n < 0 || i.n >= int64(len(a.a.el)) {
		rt(line, "index out of range")
	}
	return a.a.el[i.n]
}

func binop(op string, l, r Value, line int) Value {
	if op == "==" || op == "!=" {
		var eq bool
		switch {
		case l.a == nil && r.a == nil:
			eq = l.n == r.n
		case l.a != nil && r.a != nil:
			eq = l.a == r.a
		default:
			rt(line, "type error")
		}
		if op == "!=" {
			eq = !eq
		}
		return boolV(eq)
	}
	if l.a != nil || r.a != nil {
		rt(line, "type error")
	}
	a, b := l.n, r.n
	switch op {
	case "+":
		s := a + b
		if (a > 0 && b > 0 && s < 0) || (a < 0 && b < 0 && s >= 0) {
			rt(line, "overflow")
		}
		return Value{n: s}
	case "-":
		s := a - b
		if (a >= 0 && b < 0 && s < 0) || (a < 0 && b > 0 && s >= 0) {
			rt(line, "overflow")
		}
		return Value{n: s}
	case "*":
		if a == 0 || b == 0 {
			return Value{}
		}
		if (a == -1 && b == minI64) || (b == -1 && a == minI64) {
			rt(line, "overflow")
		}
		s := a * b
		if s/b != a {
			rt(line, "overflow")
		}
		return Value{n: s}
	case "/":
		if b == 0 {
			rt(line, "division by zero")
		}
		if a == minI64 && b == -1 {
			rt(line, "overflow")
		}
		return Value{n: a / b}
	case "%":
		if b == 0 {
			rt(line, "division by zero")
		}
		if b == -1 {
			return Value{}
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

func callFunc(e *CallExpr, sc *Scope) Value {
	fd, ok := funcs[e.name]
	if !ok {
		rt(e.line, "undefined function")
	}
	if len(e.args) != len(fd.params) {
		rt(e.line, "wrong argument count")
	}
	args := make([]Value, len(e.args))
	for i, x := range e.args {
		args[i] = eval(x, sc)
	}
	if depth >= 1000 {
		rt(e.line, "stack overflow")
	}
	depth++
	fs := &Scope{}
	for i, p := range fd.params {
		v := args[i]
		fs.vars = append(fs.vars, binding{p, &v})
	}
	ctl, v := execList(fd.body, fs)
	depth--
	if ctl == ctlRet {
		return v
	}
	return Value{}
}

func eval(e Expr, sc *Scope) Value {
	switch e := e.(type) {
	case *IntLit:
		return Value{n: e.v}
	case *VarRef:
		p := sc.lookup(e.name)
		if p == nil {
			rt(e.line, "undefined variable")
		}
		return *p
	case *IndexExpr:
		a := eval(e.base, sc)
		i := eval(e.idx, sc)
		return indexGet(a, i, e.line)
	case *CallExpr:
		return callFunc(e, sc)
	case *UnaryExpr:
		x := eval(e.x, sc)
		if x.a != nil {
			rt(e.line, "type error")
		}
		if e.op == "-" {
			if x.n == minI64 {
				rt(e.line, "overflow")
			}
			return Value{n: -x.n}
		}
		return boolV(x.n == 0)
	case *AndExpr:
		l := eval(e.l, sc)
		if l.a != nil {
			rt(e.line, "type error")
		}
		if l.n == 0 {
			return Value{}
		}
		r := eval(e.r, sc)
		if r.a != nil {
			rt(e.line, "type error")
		}
		return boolV(r.n != 0)
	case *OrExpr:
		l := eval(e.l, sc)
		if l.a != nil {
			rt(e.line, "type error")
		}
		if l.n != 0 {
			return Value{n: 1}
		}
		r := eval(e.r, sc)
		if r.a != nil {
			rt(e.line, "type error")
		}
		return boolV(r.n != 0)
	case *BinExpr:
		l := eval(e.l, sc)
		r := eval(e.r, sc)
		return binop(e.op, l, r, e.line)
	case *ArrayLit:
		el := make([]Value, len(e.elems))
		for i, x := range e.elems {
			el[i] = eval(x, sc)
		}
		return Value{a: &Array{el: el}}
	case *ArrayNew:
		x := eval(e.x, sc)
		if x.a != nil {
			rt(e.line, "type error")
		}
		if x.n < 0 {
			rt(e.line, "negative size")
		}
		return Value{a: &Array{el: make([]Value, x.n)}}
	case *LenExpr:
		x := eval(e.x, sc)
		if x.a == nil {
			rt(e.line, "type error")
		}
		return Value{n: int64(len(x.a.el))}
	}
	return Value{}
}

func execList(stmts []Stmt, sc *Scope) (int, Value) {
	for _, s := range stmts {
		c, v := exec(s, sc)
		if c != ctlNone {
			return c, v
		}
	}
	return ctlNone, Value{}
}

func exec(s Stmt, sc *Scope) (int, Value) {
	switch s := s.(type) {
	case *LetStmt:
		v := eval(s.e, sc)
		sc.vars = append(sc.vars, binding{s.name, &v})
	case *AssignVar:
		p := sc.lookup(s.name)
		if p == nil {
			rt(s.line, "undefined variable")
		}
		v := eval(s.e, sc)
		*p = v
	case *AssignIndex:
		p := sc.lookup(s.name)
		if p == nil {
			rt(s.line, "undefined variable")
		}
		cur := *p
		k := len(s.idxs)
		for j := 0; j < k-1; j++ {
			iv := eval(s.idxs[j].e, sc)
			cur = indexGet(cur, iv, s.idxs[j].line)
		}
		last := s.idxs[k-1]
		iv := eval(last.e, sc)
		v := eval(s.e, sc)
		if cur.a == nil || iv.a != nil {
			rt(last.line, "type error")
		}
		if iv.n < 0 || iv.n >= int64(len(cur.a.el)) {
			rt(last.line, "index out of range")
		}
		cur.a.el[iv.n] = v
	case *ExprStmt:
		eval(s.e, sc)
	case *PrintStmt:
		v := eval(s.e, sc)
		writeVal(out, v, nil)
		out.WriteByte('\n')
	case *IfStmt:
		c := eval(s.cond, sc)
		if c.a != nil {
			rt(s.line, "type error")
		}
		if c.n != 0 {
			return execList(s.then, &Scope{parent: sc})
		}
		if s.els != nil {
			return exec(s.els, sc)
		}
	case *WhileStmt:
		for {
			c := eval(s.cond, sc)
			if c.a != nil {
				rt(s.line, "type error")
			}
			if c.n == 0 {
				break
			}
			ctl, v := execList(s.body, &Scope{parent: sc})
			if ctl == ctlBreak {
				break
			}
			if ctl == ctlRet {
				return ctl, v
			}
		}
	case *BreakStmt:
		return ctlBreak, Value{}
	case *ContinueStmt:
		return ctlCont, Value{}
	case *ReturnStmt:
		if s.e == nil {
			return ctlRet, Value{}
		}
		return ctlRet, eval(s.e, sc)
	case *BlockStmt:
		return execList(s.body, &Scope{parent: sc})
	}
	return ctlNone, Value{}
}

func writeVal(w *bufio.Writer, v Value, stack []*Array) {
	if v.a == nil {
		w.WriteString(strconv.FormatInt(v.n, 10))
		return
	}
	for _, x := range stack {
		if x == v.a {
			w.WriteString("[...]")
			return
		}
	}
	stack = append(stack, v.a)
	w.WriteByte('[')
	for i, x := range v.a.el {
		if i > 0 {
			w.WriteString(", ")
		}
		writeVal(w, x, stack)
	}
	w.WriteByte(']')
}

func runProg(top []Stmt) (res *RtErr) {
	defer func() {
		if r := recover(); r != nil {
			if e, ok := r.(RtErr); ok {
				res = &e
				return
			}
			panic(r)
		}
	}()
	sc := &Scope{}
	execList(top, sc)
	return nil
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	toks := lex(string(data))
	prog, errLine, ok := parseAll(toks)
	if !ok {
		fmt.Printf("SYNTAX ERROR line %d\n", errLine)
		return
	}
	out = bufio.NewWriterSize(os.Stdout, 1<<16)
	funcs = prog.funcs
	rerr := runProg(prog.top)
	if rerr != nil {
		fmt.Fprintf(out, "RUNTIME ERROR line %d: %s\n", rerr.line, rerr.kind)
	}
	out.Flush()
}
```