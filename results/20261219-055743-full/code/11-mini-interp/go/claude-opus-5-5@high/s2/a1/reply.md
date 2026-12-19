The program reads all of stdin, then works in three stages: a lexer, a parser that also checks the static rules, and a tree-walking evaluator.

**Lexer**
- It always takes the longest token.
- A bad character or an integer literal above 9223372036854775807 becomes an `INVALID` token. The parser fails as soon as it reaches that token, so an earlier syntax error is reported first.
- The end-of-input token carries the line of the last real token. That gives the right line when the program ends too early.

**Parser**
- It is recursive descent and fails at the first token that cannot continue a valid program.
- For a statement that starts like an expression, it parses an expression first. If an `=` follows, it checks that the expression is a variable plus zero or more indexes, with no parentheses (kept as explicit `Paren` nodes so `(a) = 1` can be rejected). If not, the error is at the `=`.
- Comparison chains need no special code: the second `<` or `==` simply fails where a `;` or `)` is expected.
- The static rules are checked when the offending token is consumed:
  - `break` and `continue` outside a loop.
  - `return` outside a function.
  - Duplicate function names and duplicate parameters.
  - Duplicate `let` in the same block, with a function's parameters counted as part of its body block.

**Evaluator**
- Values are a small struct: an `int64`, or a pointer to an array.
- Each function call gets its own variable list. Entering a block remembers the list's length and leaving it truncates back, so searching from the end finds the innermost variable first.
- Runtime errors are raised as panics and recovered at the top. Output printed so far is flushed before the error line.
- The order of evaluation and checks follows the spec, including:
  - The step order of a call.
  - The step order of an indexed assignment.
  - Short-circuit `&&` and `||`.
  - Overflow checks, including `-9223372036854775808 / -1`.
- The call limit allows exactly 1000 active calls.
- Printing tracks the arrays currently being printed, so a cycle prints as `[...]`.

```go
package main

import (
	"bufio"
	"io"
	"math"
	"os"
	"strconv"
)

const (
	tEOF = iota
	tInvalid
	tInt
	tIdent
	tFn
	tLet
	tIf
	tElse
	tWhile
	tBreak
	tContinue
	tReturn
	tPrint
	tArray
	tLen
	tPlus
	tMinus
	tStar
	tSlash
	tPercent
	tEq
	tNe
	tLt
	tLe
	tGt
	tGe
	tAnd
	tOr
	tNot
	tAssign
	tLParen
	tRParen
	tLBrack
	tRBrack
	tLBrace
	tRBrace
	tComma
	tSemi
)

var keywords = map[string]int{"fn": tFn, "let": tLet, "if": tIf, "else": tElse, "while": tWhile, "break": tBreak, "continue": tContinue, "return": tReturn, "print": tPrint, "array": tArray, "len": tLen}

type Token struct {
	k    int
	s    string
	v    int64
	line int
}

func isDigit(c byte) bool  { return c >= '0' && c <= '9' }
func isLetter(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }

func lex(src string) []Token {
	var toks []Token
	line := 1
	i := 0
	n := len(src)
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
			ov := false
			var v int64
			for j < n && isDigit(src[j]) {
				d := int64(src[j] - '0')
				if !ov {
					if v > (math.MaxInt64-d)/10 {
						ov = true
					} else {
						v = v*10 + d
					}
				}
				j++
			}
			if ov {
				toks = append(toks, Token{k: tInvalid, line: line})
			} else {
				toks = append(toks, Token{k: tInt, v: v, line: line})
			}
			i = j
			continue
		}
		if isLetter(c) {
			j := i
			for j < n && (isLetter(src[j]) || isDigit(src[j])) {
				j++
			}
			s := src[i:j]
			if k, ok := keywords[s]; ok {
				toks = append(toks, Token{k: k, s: s, line: line})
			} else {
				toks = append(toks, Token{k: tIdent, s: s, line: line})
			}
			i = j
			continue
		}
		var nx byte
		if i+1 < n {
			nx = src[i+1]
		}
		k := -1
		l := 1
		switch c {
		case '=':
			if nx == '=' {
				k, l = tEq, 2
			} else {
				k = tAssign
			}
		case '!':
			if nx == '=' {
				k, l = tNe, 2
			} else {
				k = tNot
			}
		case '<':
			if nx == '=' {
				k, l = tLe, 2
			} else {
				k = tLt
			}
		case '>':
			if nx == '=' {
				k, l = tGe, 2
			} else {
				k = tGt
			}
		case '&':
			if nx == '&' {
				k, l = tAnd, 2
			}
		case '|':
			if nx == '|' {
				k, l = tOr, 2
			}
		case '+':
			k = tPlus
		case '-':
			k = tMinus
		case '*':
			k = tStar
		case '/':
			k = tSlash
		case '%':
			k = tPercent
		case '(':
			k = tLParen
		case ')':
			k = tRParen
		case '[':
			k = tLBrack
		case ']':
			k = tRBrack
		case '{':
			k = tLBrace
		case '}':
			k = tRBrace
		case ',':
			k = tComma
		case ';':
			k = tSemi
		}
		if k < 0 {
			toks = append(toks, Token{k: tInvalid, line: line})
			i++
		} else {
			toks = append(toks, Token{k: k, line: line})
			i += l
		}
	}
	el := 1
	if len(toks) > 0 {
		el = toks[len(toks)-1].line
	}
	toks = append(toks, Token{k: tEOF, line: el})
	return toks
}

// AST
type Expr interface{}
type Stmt interface{}

type IntLit struct{ v int64 }
type VarRef struct {
	name string
	line int
}
type Paren struct{ e Expr }
type Call struct {
	name string
	args []Expr
	line int
}
type ArrayNew struct {
	e    Expr
	line int
}
type LenE struct {
	e    Expr
	line int
}
type ArrLit struct{ elems []Expr }
type Index struct {
	a, i Expr
	line int
}
type Unary struct {
	op   int
	e    Expr
	line int
}
type Bin struct {
	op   int
	l, r Expr
	line int
}

type Let struct {
	name string
	e    Expr
}
type Assign struct {
	name     string
	nameLine int
	idx      []Expr
	idxLines []int
	e        Expr
}
type ExprStmt struct{ e Expr }
type Print struct{ e Expr }
type If struct {
	cond Expr
	then []Stmt
	els  []Stmt
	line int
}
type While struct {
	cond Expr
	body []Stmt
	line int
}
type Break struct{}
type Continue struct{}
type Return struct{ e Expr }
type Block struct{ stmts []Stmt }

type Func struct {
	name   string
	params []string
	body   []Stmt
}

type synErr struct{ line int }

type Parser struct {
	toks  []Token
	p     int
	funcs map[string]*Func
	top   []Stmt
}

func (ps *Parser) cur() Token { return ps.toks[ps.p] }
func (ps *Parser) fail(t Token) { panic(synErr{t.line}) }
func (ps *Parser) expect(k int) Token {
	t := ps.toks[ps.p]
	if t.k != k {
		ps.fail(t)
	}
	ps.p++
	return t
}

func (ps *Parser) parseProgram() {
	decl := map[string]bool{}
	for ps.cur().k != tEOF {
		if ps.cur().k == tFn {
			ps.parseFunc()
		} else {
			ps.top = append(ps.top, ps.parseStmt(false, false, decl))
		}
	}
}

func (ps *Parser) parseFunc() {
	ps.p++
	nt := ps.expect(tIdent)
	if _, ok := ps.funcs[nt.s]; ok {
		ps.fail(nt)
	}
	f := &Func{name: nt.s}
	ps.funcs[nt.s] = f
	ps.expect(tLParen)
	decl := map[string]bool{}
	if ps.cur().k != tRParen {
		for {
			pt := ps.expect(tIdent)
			if decl[pt.s] {
				ps.fail(pt)
			}
			decl[pt.s] = true
			f.params = append(f.params, pt.s)
			if ps.cur().k == tComma {
				ps.p++
				continue
			}
			break
		}
	}
	ps.expect(tRParen)
	f.body = ps.parseBlock(false, true, decl)
}

func (ps *Parser) parseBlock(inLoop, inFunc bool, decl map[string]bool) []Stmt {
	ps.expect(tLBrace)
	if decl == nil {
		decl = map[string]bool{}
	}
	var stmts []Stmt
	for ps.cur().k != tRBrace {
		stmts = append(stmts, ps.parseStmt(inLoop, inFunc, decl))
	}
	ps.p++
	return stmts
}

func isTarget(e Expr) bool {
	switch n := e.(type) {
	case *VarRef:
		return true
	case *Index:
		return isTarget(n.a)
	}
	return false
}

func (ps *Parser) parseStmt(inLoop, inFunc bool, decl map[string]bool) Stmt {
	t := ps.cur()
	switch t.k {
	case tLet:
		ps.p++
		nt := ps.expect(tIdent)
		if decl[nt.s] {
			ps.fail(nt)
		}
		decl[nt.s] = true
		ps.expect(tAssign)
		e := ps.parseExpr()
		ps.expect(tSemi)
		return &Let{nt.s, e}
	case tPrint:
		ps.p++
		e := ps.parseExpr()
		ps.expect(tSemi)
		return &Print{e}
	case tIf:
		return ps.parseIf(inLoop, inFunc)
	case tWhile:
		ps.p++
		ps.expect(tLParen)
		c := ps.parseExpr()
		ps.expect(tRParen)
		body := ps.parseBlock(true, inFunc, nil)
		return &While{c, body, t.line}
	case tBreak:
		if !inLoop {
			ps.fail(t)
		}
		ps.p++
		ps.expect(tSemi)
		return &Break{}
	case tContinue:
		if !inLoop {
			ps.fail(t)
		}
		ps.p++
		ps.expect(tSemi)
		return &Continue{}
	case tReturn:
		if !inFunc {
			ps.fail(t)
		}
		ps.p++
		if ps.cur().k == tSemi {
			ps.p++
			return &Return{nil}
		}
		e := ps.parseExpr()
		ps.expect(tSemi)
		return &Return{e}
	case tLBrace:
		return &Block{ps.parseBlock(inLoop, inFunc, nil)}
	}
	e := ps.parseExpr()
	if ps.cur().k == tAssign {
		if !isTarget(e) {
			ps.fail(ps.cur())
		}
		ps.p++
		rhs := ps.parseExpr()
		ps.expect(tSemi)
		a := &Assign{e: rhs}
		var idx []Expr
		var lines []int
		cur := e
		for {
			if ix, ok := cur.(*Index); ok {
				idx = append(idx, ix.i)
				lines = append(lines, ix.line)
				cur = ix.a
			} else {
				break
			}
		}
		v := cur.(*VarRef)
		a.name = v.name
		a.nameLine = v.line
		for i, j := 0, len(idx)-1; i < j; i, j = i+1, j-1 {
			idx[i], idx[j] = idx[j], idx[i]
			lines[i], lines[j] = lines[j], lines[i]
		}
		a.idx = idx
		a.idxLines = lines
		return a
	}
	ps.expect(tSemi)
	return &ExprStmt{e}
}

func (ps *Parser) parseIf(inLoop, inFunc bool) Stmt {
	t := ps.expect(tIf)
	ps.expect(tLParen)
	c := ps.parseExpr()
	ps.expect(tRParen)
	then := ps.parseBlock(inLoop, inFunc, nil)
	var els []Stmt
	if ps.cur().k == tElse {
		ps.p++
		if ps.cur().k == tIf {
			els = []Stmt{ps.parseIf(inLoop, inFunc)}
		} else {
			els = ps.parseBlock(inLoop, inFunc, nil)
			if els == nil {
				els = []Stmt{}
			}
		}
	}
	return &If{c, then, els, t.line}
}

func (ps *Parser) parseExpr() Expr {
	l := ps.parseAnd()
	for ps.cur().k == tOr {
		t := ps.cur()
		ps.p++
		r := ps.parseAnd()
		l = &Bin{tOr, l, r, t.line}
	}
	return l
}

func (ps *Parser) parseAnd() Expr {
	l := ps.parseEq()
	for ps.cur().k == tAnd {
		t := ps.cur()
		ps.p++
		r := ps.parseEq()
		l = &Bin{tAnd, l, r, t.line}
	}
	return l
}

func (ps *Parser) parseEq() Expr {
	l := ps.parseRel()
	if k := ps.cur().k; k == tEq || k == tNe {
		t := ps.cur()
		ps.p++
		r := ps.parseRel()
		l = &Bin{k, l, r, t.line}
	}
	return l
}

func (ps *Parser) parseRel() Expr {
	l := ps.parseSum()
	if k := ps.cur().k; k == tLt || k == tLe || k == tGt || k == tGe {
		t := ps.cur()
		ps.p++
		r := ps.parseSum()
		l = &Bin{k, l, r, t.line}
	}
	return l
}

func (ps *Parser) parseSum() Expr {
	l := ps.parseProduct()
	for {
		k := ps.cur().k
		if k != tPlus && k != tMinus {
			break
		}
		t := ps.cur()
		ps.p++
		r := ps.parseProduct()
		l = &Bin{k, l, r, t.line}
	}
	return l
}

func (ps *Parser) parseProduct() Expr {
	l := ps.parseUnary()
	for {
		k := ps.cur().k
		if k != tStar && k != tSlash && k != tPercent {
			break
		}
		t := ps.cur()
		ps.p++
		r := ps.parseUnary()
		l = &Bin{k, l, r, t.line}
	}
	return l
}

func (ps *Parser) parseUnary() Expr {
	t := ps.cur()
	if t.k == tMinus || t.k == tNot {
		ps.p++
		e := ps.parseUnary()
		return &Unary{t.k, e, t.line}
	}
	return ps.parsePostfix()
}

func (ps *Parser) parsePostfix() Expr {
	e := ps.parsePrimary()
	for ps.cur().k == tLBrack {
		t := ps.cur()
		ps.p++
		i := ps.parseExpr()
		ps.expect(tRBrack)
		e = &Index{e, i, t.line}
	}
	return e
}

func (ps *Parser) parseArgs(end int) []Expr {
	args := []Expr{}
	if ps.cur().k != end {
		for {
			args = append(args, ps.parseExpr())
			if ps.cur().k == tComma {
				ps.p++
				continue
			}
			break
		}
	}
	ps.expect(end)
	return args
}

func (ps *Parser) parsePrimary() Expr {
	t := ps.cur()
	switch t.k {
	case tInt:
		ps.p++
		return &IntLit{t.v}
	case tIdent:
		ps.p++
		if ps.cur().k == tLParen {
			ps.p++
			args := ps.parseArgs(tRParen)
			return &Call{t.s, args, t.line}
		}
		return &VarRef{t.s, t.line}
	case tArray:
		ps.p++
		ps.expect(tLParen)
		e := ps.parseExpr()
		ps.expect(tRParen)
		return &ArrayNew{e, t.line}
	case tLen:
		ps.p++
		ps.expect(tLParen)
		e := ps.parseExpr()
		ps.expect(tRParen)
		return &LenE{e, t.line}
	case tLParen:
		ps.p++
		e := ps.parseExpr()
		ps.expect(tRParen)
		return &Paren{e}
	case tLBrack:
		ps.p++
		args := ps.parseArgs(tRBrack)
		return &ArrLit{args}
	}
	ps.fail(t)
	return nil
}

// Runtime
type Arr struct{ e []Value }
type Value struct {
	a *Arr
	i int64
}

type rtErr struct {
	line int
	kind string
}

func rt(line int, kind string) { panic(rtErr{line, kind}) }

type Env struct {
	names []string
	vals  []Value
}

func (e *Env) lookup(name string) int {
	for k := len(e.names) - 1; k >= 0; k-- {
		if e.names[k] == name {
			return k
		}
	}
	return -1
}

const (
	ctlNone = iota
	ctlBreak
	ctlCont
	ctlRet
)

type Interp struct {
	funcs map[string]*Func
	depth int
	ret   Value
	out   *bufio.Writer
	stack []*Arr
	buf   []byte
}

func b2v(b bool) Value {
	if b {
		return Value{i: 1}
	}
	return Value{}
}

func indexVal(a, i Value, line int) Value {
	if a.a == nil || i.a != nil {
		rt(line, "type error")
	}
	if i.i < 0 || i.i >= int64(len(a.a.e)) {
		rt(line, "index out of range")
	}
	return a.a.e[i.i]
}

func (in *Interp) eval(env *Env, e Expr) Value {
	switch n := e.(type) {
	case *IntLit:
		return Value{i: n.v}
	case *VarRef:
		k := env.lookup(n.name)
		if k < 0 {
			rt(n.line, "undefined variable")
		}
		return env.vals[k]
	case *Paren:
		return in.eval(env, n.e)
	case *Call:
		f := in.funcs[n.name]
		if f == nil {
			rt(n.line, "undefined function")
		}
		if len(n.args) != len(f.params) {
			rt(n.line, "wrong argument count")
		}
		args := make([]Value, len(n.args), len(n.args)+4)
		for i, a := range n.args {
			args[i] = in.eval(env, a)
		}
		if in.depth >= 1000 {
			rt(n.line, "stack overflow")
		}
		in.depth++
		names := make([]string, len(f.params), len(f.params)+4)
		copy(names, f.params)
		ne := &Env{names: names, vals: args}
		c := in.execList(ne, f.body)
		in.depth--
		if c == ctlRet {
			v := in.ret
			in.ret = Value{}
			return v
		}
		return Value{}
	case *ArrayNew:
		v := in.eval(env, n.e)
		if v.a != nil {
			rt(n.line, "type error")
		}
		if v.i < 0 {
			rt(n.line, "negative size")
		}
		return Value{a: &Arr{e: make([]Value, v.i)}}
	case *LenE:
		v := in.eval(env, n.e)
		if v.a == nil {
			rt(n.line, "type error")
		}
		return Value{i: int64(len(v.a.e))}
	case *ArrLit:
		el := make([]Value, len(n.elems))
		for i, x := range n.elems {
			el[i] = in.eval(env, x)
		}
		return Value{a: &Arr{e: el}}
	case *Index:
		a := in.eval(env, n.a)
		i := in.eval(env, n.i)
		return indexVal(a, i, n.line)
	case *Unary:
		v := in.eval(env, n.e)
		if v.a != nil {
			rt(n.line, "type error")
		}
		if n.op == tMinus {
			if v.i == math.MinInt64 {
				rt(n.line, "overflow")
			}
			return Value{i: -v.i}
		}
		return b2v(v.i == 0)
	case *Bin:
		switch n.op {
		case tAnd:
			l := in.eval(env, n.l)
			if l.a != nil {
				rt(n.line, "type error")
			}
			if l.i == 0 {
				return Value{}
			}
			r := in.eval(env, n.r)
			if r.a != nil {
				rt(n.line, "type error")
			}
			return b2v(r.i != 0)
		case tOr:
			l := in.eval(env, n.l)
			if l.a != nil {
				rt(n.line, "type error")
			}
			if l.i != 0 {
				return Value{i: 1}
			}
			r := in.eval(env, n.r)
			if r.a != nil {
				rt(n.line, "type error")
			}
			return b2v(r.i != 0)
		}
		l := in.eval(env, n.l)
		r := in.eval(env, n.r)
		if n.op == tEq || n.op == tNe {
			var eq bool
			if l.a == nil && r.a == nil {
				eq = l.i == r.i
			} else if l.a != nil && r.a != nil {
				eq = l.a == r.a
			} else {
				rt(n.line, "type error")
			}
			if n.op == tEq {
				return b2v(eq)
			}
			return b2v(!eq)
		}
		if l.a != nil || r.a != nil {
			rt(n.line, "type error")
		}
		a, b := l.i, r.i
		switch n.op {
		case tPlus:
			s := a + b
			if (b > 0 && s < a) || (b < 0 && s > a) {
				rt(n.line, "overflow")
			}
			return Value{i: s}
		case tMinus:
			s := a - b
			if (b > 0 && s > a) || (b < 0 && s < a) {
				rt(n.line, "overflow")
			}
			return Value{i: s}
		case tStar:
			if a == 0 || b == 0 {
				return Value{}
			}
			if (a == -1 && b == math.MinInt64) || (b == -1 && a == math.MinInt64) {
				rt(n.line, "overflow")
			}
			s := a * b
			if s/b != a {
				rt(n.line, "overflow")
			}
			return Value{i: s}
		case tSlash:
			if b == 0 {
				rt(n.line, "division by zero")
			}
			if a == math.MinInt64 && b == -1 {
				rt(n.line, "overflow")
			}
			return Value{i: a / b}
		case tPercent:
			if b == 0 {
				rt(n.line, "division by zero")
			}
			if b == -1 {
				return Value{}
			}
			return Value{i: a % b}
		case tLt:
			return b2v(a < b)
		case tLe:
			return b2v(a <= b)
		case tGt:
			return b2v(a > b)
		case tGe:
			return b2v(a >= b)
		}
	}
	return Value{}
}

func (in *Interp) execList(env *Env, stmts []Stmt) int {
	for _, s := range stmts {
		if c := in.exec(env, s); c != ctlNone {
			return c
		}
	}
	return ctlNone
}

func (in *Interp) execBlock(env *Env, stmts []Stmt) int {
	mark := len(env.names)
	c := in.execList(env, stmts)
	env.names = env.names[:mark]
	env.vals = env.vals[:mark]
	return c
}

func (in *Interp) writeVal(v Value) {
	if v.a == nil {
		in.buf = strconv.AppendInt(in.buf, v.i, 10)
		return
	}
	for _, s := range in.stack {
		if s == v.a {
			in.buf = append(in.buf, "[...]"...)
			return
		}
	}
	in.stack = append(in.stack, v.a)
	in.buf = append(in.buf, '[')
	for i, x := range v.a.e {
		if i > 0 {
			in.buf = append(in.buf, ", "...)
		}
		in.writeVal(x)
	}
	in.buf = append(in.buf, ']')
	in.stack = in.stack[:len(in.stack)-1]
}

func (in *Interp) exec(env *Env, s Stmt) int {
	switch n := s.(type) {
	case *Let:
		v := in.eval(env, n.e)
		env.names = append(env.names, n.name)
		env.vals = append(env.vals, v)
	case *Assign:
		k := env.lookup(n.name)
		if k < 0 {
			rt(n.nameLine, "undefined variable")
		}
		if len(n.idx) == 0 {
			v := in.eval(env, n.e)
			env.vals[k] = v
			return ctlNone
		}
		cur := env.vals[k]
		last := len(n.idx) - 1
		for j := 0; j < last; j++ {
			iv := in.eval(env, n.idx[j])
			cur = indexVal(cur, iv, n.idxLines[j])
		}
		li := in.eval(env, n.idx[last])
		v := in.eval(env, n.e)
		ln := n.idxLines[last]
		if cur.a == nil || li.a != nil {
			rt(ln, "type error")
		}
		if li.i < 0 || li.i >= int64(len(cur.a.e)) {
			rt(ln, "index out of range")
		}
		cur.a.e[li.i] = v
	case *ExprStmt:
		in.eval(env, n.e)
	case *Print:
		v := in.eval(env, n.e)
		in.buf = in.buf[:0]
		in.writeVal(v)
		in.buf = append(in.buf, '\n')
		in.out.Write(in.buf)
	case *If:
		c := in.eval(env, n.cond)
		if c.a != nil {
			rt(n.line, "type error")
		}
		if c.i != 0 {
			return in.execBlock(env, n.then)
		} else if n.els != nil {
			return in.execBlock(env, n.els)
		}
	case *While:
		for {
			c := in.eval(env, n.cond)
			if c.a != nil {
				rt(n.line, "type error")
			}
			if c.i == 0 {
				break
			}
			r := in.execBlock(env, n.body)
			if r == ctlBreak {
				break
			}
			if r == ctlRet {
				return r
			}
		}
	case *Break:
		return ctlBreak
	case *Continue:
		return ctlCont
	case *Return:
		if n.e == nil {
			in.ret = Value{}
		} else {
			in.ret = in.eval(env, n.e)
		}
		return ctlRet
	case *Block:
		return in.execBlock(env, n.stmts)
	}
	return ctlNone
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()
	toks := lex(string(data))
	ps := &Parser{toks: toks, funcs: map[string]*Func{}}
	ok := func() (res bool) {
		defer func() {
			if r := recover(); r != nil {
				if se, k := r.(synErr); k {
					out.WriteString("SYNTAX ERROR line " + strconv.Itoa(se.line) + "\n")
					res = false
					return
				}
				panic(r)
			}
		}()
		ps.parseProgram()
		return true
	}()
	if !ok {
		return
	}
	in := &Interp{funcs: ps.funcs, out: out}
	func() {
		defer func() {
			if r := recover(); r != nil {
				if re, k := r.(rtErr); k {
					out.WriteString("RUNTIME ERROR line " + strconv.Itoa(re.line) + ": " + re.kind + "\n")
					return
				}
				panic(r)
			}
		}()
		env := &Env{}
		in.execList(env, ps.top)
	}()
}
```