The program has three stages: a lexer, a recursive-descent parser that also enforces the static rules, and a tree-walking interpreter.

**Lexer**
- A literal larger than `9223372036854775807`, or any character outside the language, becomes an `INVALID` token. Lexing stops there.
- The parser never accepts an `INVALID` token. So an earlier syntax error is always reported first, and otherwise the error lands exactly on the invalid token.
- The end-of-input token carries the line of the last real token. A program that ends too early is therefore reported at that line.
- Carriage returns are treated as whitespace. The spec does not mention them; this is a lenient choice.

**Parser and syntax errors**
- The parser fails at the first token it cannot accept, which is the error token.
- The static rules are checked at the offending token as it is read. These are `break`/`continue` outside a loop, `return` outside a function, duplicate function names, duplicate parameters, and a repeated `let` in the same block.
- Comparison chains need no special handling. After one `==` or `<`, a second one is not accepted, so parsing fails at that operator.
- Assignment is recognised by parsing an expression first. If `=` follows, the expression must be a bare variable with zero or more indexes and no parentheses; otherwise the error is at the `=`.

**Interpreter**
- Variables live on one stack of (name, value) entries. Each function call records a base index, so a function never sees its caller's or the top level's variables.
- Each block truncates the stack back to its starting length when it ends.
- Runtime errors are raised with `panic` and recovered at the top. The output printed so far is then flushed, followed by `RUNTIME ERROR line N: KIND`.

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
	val  int64
}

var keywords = map[string]bool{"fn": true, "let": true, "if": true, "else": true, "while": true, "break": true, "continue": true, "return": true, "print": true, "array": true, "len": true}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }
func isAlpha(c byte) bool { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }

func lex(src string) []Token {
	var toks []Token
	line := 1
	i, n := 0, len(src)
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
			var v uint64
			over := false
			for j < n && isDigit(src[j]) {
				d := uint64(src[j] - '0')
				if !over {
					if v > (math.MaxInt64-d)/10 {
						over = true
					} else {
						v = v*10 + d
					}
				}
				j++
			}
			if over {
				toks = append(toks, Token{kind: "INVALID", line: line})
				break
			}
			toks = append(toks, Token{kind: "INT", line: line, val: int64(v)})
			i = j
			continue
		}
		if isAlpha(c) {
			j := i
			for j < n && (isAlpha(src[j]) || isDigit(src[j])) {
				j++
			}
			w := src[i:j]
			if keywords[w] {
				toks = append(toks, Token{kind: w, line: line})
			} else {
				toks = append(toks, Token{kind: "IDENT", text: w, line: line})
			}
			i = j
			continue
		}
		if i+1 < n {
			two := src[i : i+2]
			if two == "==" || two == "!=" || two == "<=" || two == ">=" || two == "&&" || two == "||" {
				toks = append(toks, Token{kind: two, line: line})
				i += 2
				continue
			}
		}
		switch c {
		case '+', '-', '*', '/', '%', '<', '>', '!', '=', '(', ')', '[', ']', '{', '}', ',', ';':
			toks = append(toks, Token{kind: string(c), line: line})
			i++
			continue
		}
		toks = append(toks, Token{kind: "INVALID", line: line})
		break
	}
	ll := 1
	if len(toks) > 0 {
		ll = toks[len(toks)-1].line
	}
	toks = append(toks, Token{kind: "EOF", line: ll})
	return toks
}

var names = map[string]int{}

func intern(s string) int {
	if id, ok := names[s]; ok {
		return id
	}
	id := len(names)
	names[s] = id
	return id
}

type Expr interface{}
type Stmt interface{}

type IntLit struct{ v int64 }
type Var struct {
	id, line int
	paren    bool
}
type Call struct {
	id, line int
	args     []Expr
}
type ArrNew struct {
	line int
	x    Expr
}
type LenE struct {
	line int
	x    Expr
}
type ArrLit struct{ elems []Expr }
type Index struct {
	base, idx Expr
	line      int
	paren     bool
}
type Unary struct {
	op   byte
	line int
	x    Expr
}
type Binary struct {
	op   int
	line int
	l, r Expr
}
type AndE struct {
	line int
	l, r Expr
}
type OrE struct {
	line int
	l, r Expr
}

const (
	opAdd = iota
	opSub
	opMul
	opDiv
	opMod
	opLt
	opLe
	opGt
	opGe
	opEq
	opNe
)

type LetS struct {
	id int
	x  Expr
}
type AssignS struct {
	id, line int
	idx      []Expr
	lines    []int
	x        Expr
}
type ExprS struct{ x Expr }
type PrintS struct{ x Expr }
type IfS struct {
	line int
	c    Expr
	then *BlockS
	els  Stmt
}
type WhileS struct {
	line int
	c    Expr
	body *BlockS
}
type BreakS struct{}
type ContinueS struct{}
type ReturnS struct{ x Expr }
type BlockS struct{ stmts []Stmt }

type Func struct {
	params []int
	body   *BlockS
}

type synErr struct{ line int }

type parser struct {
	toks   []Token
	p      int
	loop   int
	inFunc bool
	funcs  map[int]*Func
}

func (ps *parser) cur() *Token { return &ps.toks[ps.p] }
func (ps *parser) fail()       { panic(synErr{ps.cur().line}) }
func (ps *parser) expect(k string) {
	if ps.cur().kind != k {
		ps.fail()
	}
	ps.p++
}

func (ps *parser) parseProgram() []Stmt {
	scope := map[int]bool{}
	var stmts []Stmt
	for ps.cur().kind != "EOF" {
		if ps.cur().kind == "fn" {
			ps.parseFunc()
		} else {
			stmts = append(stmts, ps.parseStmt(scope))
		}
	}
	return stmts
}

func (ps *parser) parseFunc() {
	ps.p++
	t := ps.cur()
	if t.kind != "IDENT" {
		ps.fail()
	}
	id := intern(t.text)
	if _, ok := ps.funcs[id]; ok {
		ps.fail()
	}
	f := &Func{}
	ps.funcs[id] = f
	ps.p++
	ps.expect("(")
	scope := map[int]bool{}
	if ps.cur().kind == "IDENT" {
		for {
			t := ps.cur()
			if t.kind != "IDENT" {
				ps.fail()
			}
			pid := intern(t.text)
			if scope[pid] {
				ps.fail()
			}
			scope[pid] = true
			f.params = append(f.params, pid)
			ps.p++
			if ps.cur().kind == "," {
				ps.p++
				continue
			}
			break
		}
	}
	ps.expect(")")
	ps.inFunc = true
	ps.loop = 0
	f.body = ps.parseBlockWith(scope)
	ps.inFunc = false
}

func (ps *parser) parseBlockWith(scope map[int]bool) *BlockS {
	ps.expect("{")
	b := &BlockS{}
	for ps.cur().kind != "}" {
		b.stmts = append(b.stmts, ps.parseStmt(scope))
	}
	ps.p++
	return b
}

func isTarget(e Expr) bool {
	switch x := e.(type) {
	case *Var:
		return !x.paren
	case *Index:
		return !x.paren && isTarget(x.base)
	}
	return false
}

func (ps *parser) parseIf() Stmt {
	line := ps.cur().line
	ps.p++
	ps.expect("(")
	c := ps.parseExpr()
	ps.expect(")")
	th := ps.parseBlockWith(map[int]bool{})
	s := &IfS{line: line, c: c, then: th}
	if ps.cur().kind == "else" {
		ps.p++
		if ps.cur().kind == "if" {
			s.els = ps.parseIf()
		} else if ps.cur().kind == "{" {
			s.els = ps.parseBlockWith(map[int]bool{})
		} else {
			ps.fail()
		}
	}
	return s
}

func (ps *parser) parseStmt(scope map[int]bool) Stmt {
	t := ps.cur()
	switch t.kind {
	case "let":
		ps.p++
		nt := ps.cur()
		if nt.kind != "IDENT" {
			ps.fail()
		}
		id := intern(nt.text)
		if scope[id] {
			ps.fail()
		}
		scope[id] = true
		ps.p++
		ps.expect("=")
		x := ps.parseExpr()
		ps.expect(";")
		return &LetS{id, x}
	case "print":
		ps.p++
		x := ps.parseExpr()
		ps.expect(";")
		return &PrintS{x}
	case "if":
		return ps.parseIf()
	case "while":
		line := t.line
		ps.p++
		ps.expect("(")
		c := ps.parseExpr()
		ps.expect(")")
		ps.loop++
		body := ps.parseBlockWith(map[int]bool{})
		ps.loop--
		return &WhileS{line, c, body}
	case "break":
		if ps.loop == 0 {
			ps.fail()
		}
		ps.p++
		ps.expect(";")
		return &BreakS{}
	case "continue":
		if ps.loop == 0 {
			ps.fail()
		}
		ps.p++
		ps.expect(";")
		return &ContinueS{}
	case "return":
		if !ps.inFunc {
			ps.fail()
		}
		ps.p++
		if ps.cur().kind == ";" {
			ps.p++
			return &ReturnS{nil}
		}
		x := ps.parseExpr()
		ps.expect(";")
		return &ReturnS{x}
	case "{":
		return ps.parseBlockWith(map[int]bool{})
	}
	x := ps.parseExpr()
	if ps.cur().kind == "=" {
		if !isTarget(x) {
			ps.fail()
		}
		ps.p++
		rhs := ps.parseExpr()
		ps.expect(";")
		var idx []Expr
		var lines []int
		e := x
		for {
			if ix, ok := e.(*Index); ok {
				idx = append(idx, ix.idx)
				lines = append(lines, ix.line)
				e = ix.base
			} else {
				break
			}
		}
		for i, j := 0, len(idx)-1; i < j; i, j = i+1, j-1 {
			idx[i], idx[j] = idx[j], idx[i]
			lines[i], lines[j] = lines[j], lines[i]
		}
		v := e.(*Var)
		return &AssignS{id: v.id, line: v.line, idx: idx, lines: lines, x: rhs}
	}
	ps.expect(";")
	return &ExprS{x}
}

func (ps *parser) parseExpr() Expr {
	l := ps.parseAnd()
	for ps.cur().kind == "||" {
		line := ps.cur().line
		ps.p++
		r := ps.parseAnd()
		l = &OrE{line, l, r}
	}
	return l
}

func (ps *parser) parseAnd() Expr {
	l := ps.parseEquality()
	for ps.cur().kind == "&&" {
		line := ps.cur().line
		ps.p++
		r := ps.parseEquality()
		l = &AndE{line, l, r}
	}
	return l
}

func (ps *parser) parseEquality() Expr {
	l := ps.parseRelation()
	k := ps.cur().kind
	if k == "==" || k == "!=" {
		line := ps.cur().line
		ps.p++
		r := ps.parseRelation()
		op := opEq
		if k == "!=" {
			op = opNe
		}
		l = &Binary{op, line, l, r}
	}
	return l
}

func (ps *parser) parseRelation() Expr {
	l := ps.parseSum()
	k := ps.cur().kind
	op := -1
	switch k {
	case "<":
		op = opLt
	case "<=":
		op = opLe
	case ">":
		op = opGt
	case ">=":
		op = opGe
	}
	if op >= 0 {
		line := ps.cur().line
		ps.p++
		r := ps.parseSum()
		l = &Binary{op, line, l, r}
	}
	return l
}

func (ps *parser) parseSum() Expr {
	l := ps.parseProduct()
	for {
		k := ps.cur().kind
		var op int
		if k == "+" {
			op = opAdd
		} else if k == "-" {
			op = opSub
		} else {
			return l
		}
		line := ps.cur().line
		ps.p++
		r := ps.parseProduct()
		l = &Binary{op, line, l, r}
	}
}

func (ps *parser) parseProduct() Expr {
	l := ps.parseUnary()
	for {
		k := ps.cur().kind
		var op int
		if k == "*" {
			op = opMul
		} else if k == "/" {
			op = opDiv
		} else if k == "%" {
			op = opMod
		} else {
			return l
		}
		line := ps.cur().line
		ps.p++
		r := ps.parseUnary()
		l = &Binary{op, line, l, r}
	}
}

func (ps *parser) parseUnary() Expr {
	k := ps.cur().kind
	if k == "-" || k == "!" {
		line := ps.cur().line
		ps.p++
		x := ps.parseUnary()
		return &Unary{k[0], line, x}
	}
	return ps.parsePostfix()
}

func (ps *parser) parsePostfix() Expr {
	e := ps.parsePrimary()
	for ps.cur().kind == "[" {
		line := ps.cur().line
		ps.p++
		i := ps.parseExpr()
		ps.expect("]")
		e = &Index{base: e, idx: i, line: line}
	}
	return e
}

func (ps *parser) parseArgs(end string) []Expr {
	var args []Expr
	if ps.cur().kind != end {
		args = append(args, ps.parseExpr())
		for ps.cur().kind == "," {
			ps.p++
			args = append(args, ps.parseExpr())
		}
	}
	ps.expect(end)
	return args
}

func (ps *parser) parsePrimary() Expr {
	t := ps.cur()
	switch t.kind {
	case "INT":
		ps.p++
		return &IntLit{t.val}
	case "IDENT":
		id := intern(t.text)
		if ps.toks[ps.p+1].kind == "(" {
			ps.p += 2
			args := ps.parseArgs(")")
			return &Call{id, t.line, args}
		}
		ps.p++
		return &Var{id: id, line: t.line}
	case "array", "len":
		ps.p++
		ps.expect("(")
		x := ps.parseExpr()
		ps.expect(")")
		if t.kind == "array" {
			return &ArrNew{t.line, x}
		}
		return &LenE{t.line, x}
	case "(":
		ps.p++
		x := ps.parseExpr()
		ps.expect(")")
		switch v := x.(type) {
		case *Var:
			v.paren = true
		case *Index:
			v.paren = true
		}
		return x
	case "[":
		ps.p++
		args := ps.parseArgs("]")
		return &ArrLit{args}
	}
	ps.fail()
	return nil
}

// ---------- interpreter ----------

type Array struct{ el []Value }
type Value struct {
	arr *Array
	n   int64
}
type ventry struct {
	id int
	v  Value
}
type rtErr struct {
	line int
	kind string
}

var vars []ventry
var base int
var depth int
var funcs map[int]*Func
var out *bufio.Writer

func fail(line int, kind string) { panic(rtErr{line, kind}) }

func lookup(id, line int) int {
	for i := len(vars) - 1; i >= base; i-- {
		if vars[i].id == id {
			return i
		}
	}
	fail(line, "undefined variable")
	return -1
}

func indexVal(a, i Value, line int) Value {
	if a.arr == nil || i.arr != nil {
		fail(line, "type error")
	}
	if i.n < 0 || i.n >= int64(len(a.arr.el)) {
		fail(line, "index out of range")
	}
	return a.arr.el[i.n]
}

func eval(e Expr) Value {
	switch x := e.(type) {
	case *IntLit:
		return Value{n: x.v}
	case *Var:
		return vars[lookup(x.id, x.line)].v
	case *Binary:
		l := eval(x.l)
		r := eval(x.r)
		if x.op == opEq || x.op == opNe {
			var eq bool
			if l.arr == nil && r.arr == nil {
				eq = l.n == r.n
			} else if l.arr != nil && r.arr != nil {
				eq = l.arr == r.arr
			} else {
				fail(x.line, "type error")
			}
			if x.op == opNe {
				eq = !eq
			}
			if eq {
				return Value{n: 1}
			}
			return Value{n: 0}
		}
		if l.arr != nil || r.arr != nil {
			fail(x.line, "type error")
		}
		a, b := l.n, r.n
		switch x.op {
		case opAdd:
			if (b > 0 && a > math.MaxInt64-b) || (b < 0 && a < math.MinInt64-b) {
				fail(x.line, "overflow")
			}
			return Value{n: a + b}
		case opSub:
			if (b > 0 && a < math.MinInt64+b) || (b < 0 && a > math.MaxInt64+b) {
				fail(x.line, "overflow")
			}
			return Value{n: a - b}
		case opMul:
			c := a * b
			if a != 0 && (c/a != b || (a == -1 && b == math.MinInt64)) {
				fail(x.line, "overflow")
			}
			return Value{n: c}
		case opDiv:
			if b == 0 {
				fail(x.line, "division by zero")
			}
			if a == math.MinInt64 && b == -1 {
				fail(x.line, "overflow")
			}
			return Value{n: a / b}
		case opMod:
			if b == 0 {
				fail(x.line, "division by zero")
			}
			if b == -1 {
				return Value{n: 0}
			}
			return Value{n: a % b}
		}
		var res bool
		switch x.op {
		case opLt:
			res = a < b
		case opLe:
			res = a <= b
		case opGt:
			res = a > b
		case opGe:
			res = a >= b
		}
		if res {
			return Value{n: 1}
		}
		return Value{n: 0}
	case *AndE:
		l := eval(x.l)
		if l.arr != nil {
			fail(x.line, "type error")
		}
		if l.n == 0 {
			return Value{n: 0}
		}
		r := eval(x.r)
		if r.arr != nil {
			fail(x.line, "type error")
		}
		if r.n != 0 {
			return Value{n: 1}
		}
		return Value{n: 0}
	case *OrE:
		l := eval(x.l)
		if l.arr != nil {
			fail(x.line, "type error")
		}
		if l.n != 0 {
			return Value{n: 1}
		}
		r := eval(x.r)
		if r.arr != nil {
			fail(x.line, "type error")
		}
		if r.n != 0 {
			return Value{n: 1}
		}
		return Value{n: 0}
	case *Unary:
		v := eval(x.x)
		if v.arr != nil {
			fail(x.line, "type error")
		}
		if x.op == '-' {
			if v.n == math.MinInt64 {
				fail(x.line, "overflow")
			}
			return Value{n: -v.n}
		}
		if v.n == 0 {
			return Value{n: 1}
		}
		return Value{n: 0}
	case *Index:
		a := eval(x.base)
		i := eval(x.idx)
		return indexVal(a, i, x.line)
	case *ArrLit:
		arr := &Array{el: make([]Value, len(x.elems))}
		for i, el := range x.elems {
			arr.el[i] = eval(el)
		}
		return Value{arr: arr}
	case *ArrNew:
		v := eval(x.x)
		if v.arr != nil {
			fail(x.line, "type error")
		}
		if v.n < 0 {
			fail(x.line, "negative size")
		}
		return Value{arr: &Array{el: make([]Value, v.n)}}
	case *LenE:
		v := eval(x.x)
		if v.arr == nil {
			fail(x.line, "type error")
		}
		return Value{n: int64(len(v.arr.el))}
	case *Call:
		f, ok := funcs[x.id]
		if !ok {
			fail(x.line, "undefined function")
		}
		if len(x.args) != len(f.params) {
			fail(x.line, "wrong argument count")
		}
		args := make([]Value, len(x.args))
		for i, a := range x.args {
			args[i] = eval(a)
		}
		if depth >= 1000 {
			fail(x.line, "stack overflow")
		}
		depth++
		oldBase := base
		base = len(vars)
		for i, p := range f.params {
			vars = append(vars, ventry{p, args[i]})
		}
		var rv Value
		for _, s := range f.body.stmts {
			sig, r := exec(s)
			if sig == 3 {
				rv = r
				break
			}
		}
		vars = vars[:base]
		base = oldBase
		depth--
		return rv
	}
	return Value{}
}

func execBlock(b *BlockS) (int, Value) {
	mark := len(vars)
	for _, s := range b.stmts {
		sig, rv := exec(s)
		if sig != 0 {
			vars = vars[:mark]
			return sig, rv
		}
	}
	vars = vars[:mark]
	return 0, Value{}
}

func format(buf []byte, v Value, stack []*Array) []byte {
	if v.arr == nil {
		return strconv.AppendInt(buf, v.n, 10)
	}
	stack = append(stack, v.arr)
	buf = append(buf, '[')
	for i, el := range v.arr.el {
		if i > 0 {
			buf = append(buf, ',', ' ')
		}
		if el.arr != nil {
			found := false
			for _, s := range stack {
				if s == el.arr {
					found = true
					break
				}
			}
			if found {
				buf = append(buf, "[...]"...)
				continue
			}
		}
		buf = format(buf, el, stack)
	}
	buf = append(buf, ']')
	return buf
}

func exec(s Stmt) (int, Value) {
	switch x := s.(type) {
	case *LetS:
		v := eval(x.x)
		vars = append(vars, ventry{x.id, v})
	case *AssignS:
		idx := lookup(x.id, x.line)
		if len(x.idx) == 0 {
			v := eval(x.x)
			vars[idx].v = v
			return 0, Value{}
		}
		cur := vars[idx].v
		k := len(x.idx)
		for j := 0; j < k-1; j++ {
			i := eval(x.idx[j])
			cur = indexVal(cur, i, x.lines[j])
		}
		last := eval(x.idx[k-1])
		v := eval(x.x)
		ln := x.lines[k-1]
		if cur.arr == nil || last.arr != nil {
			fail(ln, "type error")
		}
		if last.n < 0 || last.n >= int64(len(cur.arr.el)) {
			fail(ln, "index out of range")
		}
		cur.arr.el[last.n] = v
	case *ExprS:
		eval(x.x)
	case *PrintS:
		v := eval(x.x)
		buf := format(nil, v, nil)
		buf = append(buf, '\n')
		out.Write(buf)
	case *IfS:
		c := eval(x.c)
		if c.arr != nil {
			fail(x.line, "type error")
		}
		if c.n != 0 {
			return execBlock(x.then)
		} else if x.els != nil {
			return exec(x.els)
		}
	case *WhileS:
		for {
			c := eval(x.c)
			if c.arr != nil {
				fail(x.line, "type error")
			}
			if c.n == 0 {
				break
			}
			sig, rv := execBlock(x.body)
			if sig == 1 {
				break
			}
			if sig == 3 {
				return sig, rv
			}
		}
	case *BreakS:
		return 1, Value{}
	case *ContinueS:
		return 2, Value{}
	case *ReturnS:
		if x.x == nil {
			return 3, Value{}
		}
		return 3, eval(x.x)
	case *BlockS:
		return execBlock(x)
	}
	return 0, Value{}
}

func main() {
	src, _ := io.ReadAll(os.Stdin)
	out = bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()
	toks := lex(string(src))
	ps := &parser{toks: toks, funcs: map[int]*Func{}}
	var prog []Stmt
	synLine := -1
	func() {
		defer func() {
			if r := recover(); r != nil {
				if se, ok := r.(synErr); ok {
					synLine = se.line
				} else {
					panic(r)
				}
			}
		}()
		prog = ps.parseProgram()
	}()
	if synLine >= 0 {
		out.WriteString("SYNTAX ERROR line " + strconv.Itoa(synLine) + "\n")
		return
	}
	funcs = ps.funcs
	func() {
		defer func() {
			if r := recover(); r != nil {
				if re, ok := r.(rtErr); ok {
					out.WriteString("RUNTIME ERROR line " + strconv.Itoa(re.line) + ": " + re.kind + "\n")
				} else {
					panic(r)
				}
			}
		}()
		for _, s := range prog {
			exec(s)
		}
	}()
}
```