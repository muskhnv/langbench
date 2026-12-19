// Mini interpreter: a lexer, a recursive-descent parser that also enforces the
// static rules, and a tree-walking evaluator. Syntax and runtime errors unwind
// with panic and are recovered in run.
package main

import (
	"bufio"
	"io"
	"math"
	"os"
	"strconv"
)

const maxCalls = 1000

// ---------------- Lexer ----------------

type tokKind int

const (
	tEnd tokKind = iota
	tInt
	tIdent
	tInvalid
	kFn
	kLet
	kIf
	kElse
	kWhile
	kBreak
	kContinue
	kReturn
	kPrint
	kArray
	kLen
	oPlus
	oMinus
	oStar
	oSlash
	oPercent
	oEq
	oNe
	oLt
	oLe
	oGt
	oGe
	oAnd
	oOr
	oNot
	oAssign
	oLParen
	oRParen
	oLBracket
	oRBracket
	oLBrace
	oRBrace
	oComma
	oSemi
)

var keywords = map[string]tokKind{
	"fn": kFn, "let": kLet, "if": kIf, "else": kElse, "while": kWhile, "break": kBreak,
	"continue": kContinue, "return": kReturn, "print": kPrint, "array": kArray, "len": kLen,
}

var twoCharOps = map[string]tokKind{
	"==": oEq, "!=": oNe, "<=": oLe, ">=": oGe, "&&": oAnd, "||": oOr,
}

var oneCharOps = map[byte]tokKind{
	'+': oPlus, '-': oMinus, '*': oStar, '/': oSlash, '%': oPercent, '<': oLt, '>': oGt,
	'!': oNot, '=': oAssign, '(': oLParen, ')': oRParen, '[': oLBracket, ']': oRBracket,
	'{': oLBrace, '}': oRBrace, ',': oComma, ';': oSemi,
}

type token struct {
	kind  tokKind
	line  int
	value int64 // tInt: the literal; tIdent: the interned name id
}

func isDigit(c byte) bool      { return c >= '0' && c <= '9' }
func isIdentStart(c byte) bool { return c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c == '_' }

// lex returns the tokens, ending with a tEnd that carries the line of the last
// token (where a premature end of the program is reported), and the number of
// distinct identifiers.
func lex(src []byte) ([]token, int) {
	var toks []token
	names := map[string]int{}
	line := 1
	for i := 0; i < len(src); {
		c := src[i]
		switch {
		case c == '\n':
			line++
			i++
		case c == ' ' || c == '\t' || c == '\r':
			i++
		case c == '#':
			for i < len(src) && src[i] != '\n' {
				i++
			}
		case isDigit(c):
			var v int64
			kind := tInt
			for ; i < len(src) && isDigit(src[i]); i++ {
				d := int64(src[i] - '0')
				if v > (math.MaxInt64-d)/10 {
					kind = tInvalid
				} else {
					v = v*10 + d
				}
			}
			toks = append(toks, token{kind, line, v})
		case isIdentStart(c):
			start := i
			for i < len(src) && (isIdentStart(src[i]) || isDigit(src[i])) {
				i++
			}
			word := string(src[start:i])
			if kw, ok := keywords[word]; ok {
				toks = append(toks, token{kw, line, 0})
				break
			}
			id, ok := names[word]
			if !ok {
				id = len(names)
				names[word] = id
			}
			toks = append(toks, token{tIdent, line, int64(id)})
		default:
			if i+1 < len(src) {
				if kind, ok := twoCharOps[string(src[i:i+2])]; ok {
					toks = append(toks, token{kind, line, 0})
					i += 2
					break
				}
			}
			kind, ok := oneCharOps[c]
			if !ok {
				kind = tInvalid
			}
			toks = append(toks, token{kind, line, 0})
			i++
		}
	}
	endLine := 1
	if len(toks) > 0 {
		endLine = toks[len(toks)-1].line
	}
	return append(toks, token{tEnd, endLine, 0}), len(names)
}

// ---------------- AST ----------------

type exprKind int

const (
	eInt exprKind = iota
	eVar
	eCall
	eArray
	eLen
	eList
	eIndex
	eNeg
	eNot
	eBinary
	eAnd
	eOr
)

type expr struct {
	kind  exprKind
	op    tokKind // eBinary: the operator
	line  int     // line of the token the expression's errors are reported at
	value int64   // eInt
	name  int     // eVar, eCall
	a, b  *expr   // operands; eIndex is a[b]
	items []*expr // eCall arguments, eList elements
}

type stmtKind int

const (
	sLet stmtKind = iota
	sAssign
	sExpr
	sPrint
	sIf
	sWhile
	sBreak
	sContinue
	sReturn
	sBlock
)

type stmt struct {
	kind   stmtKind
	line   int   // the `if` / `while` keyword
	name   int   // sLet
	target *expr // sAssign: an eVar or a chain of eIndex over an eVar
	expr   *expr // value, condition or return value (nil for `return;`)
	body   []*stmt
	orelse []*stmt
}

type function struct {
	params []int
	body   []*stmt
}

// ---------------- Parser ----------------

type syntaxError struct{ pos int }

type parser struct {
	toks       []token
	pos        int
	funcs      []*function // indexed by name id
	loopDepth  int
	inFunction bool
	declared   []int // names declared in the open blocks
	scopeStart int   // where the innermost block's names start in declared
}

func (p *parser) fail()         { panic(syntaxError{p.pos}) }
func (p *parser) peek() tokKind { return p.toks[p.pos].kind }
func (p *parser) next() token   { p.pos++; return p.toks[p.pos-1] }

func (p *parser) accept(kind tokKind) bool {
	if p.peek() != kind {
		return false
	}
	p.pos++
	return true
}

func (p *parser) expect(kind tokKind) {
	if !p.accept(kind) {
		p.fail()
	}
}

// expectIdent returns the token index of the identifier.
func (p *parser) expectIdent() int {
	if p.peek() != tIdent {
		p.fail()
	}
	p.pos++
	return p.pos - 1
}

func (p *parser) openScope() int {
	saved := p.scopeStart
	p.scopeStart = len(p.declared)
	return saved
}

func (p *parser) closeScope(saved int) {
	p.declared = p.declared[:p.scopeStart]
	p.scopeStart = saved
}

// declare adds the identifier at token `at` to the innermost scope (static rules 4 and 5).
func (p *parser) declare(at int) int {
	name := int(p.toks[at].value)
	for _, d := range p.declared[p.scopeStart:] {
		if d == name {
			p.pos = at
			p.fail()
		}
	}
	p.declared = append(p.declared, name)
	return name
}

func (p *parser) program() []*stmt {
	var top []*stmt
	for p.peek() != tEnd {
		if p.peek() == kFn {
			p.function()
		} else {
			top = append(top, p.statement())
		}
	}
	return top
}

func (p *parser) function() {
	p.pos++ // fn
	at := p.expectIdent()
	id := p.toks[at].value
	if p.funcs[id] != nil {
		p.pos = at
		p.fail()
	}
	f := &function{}
	p.funcs[id] = f
	p.expect(oLParen)
	saved := p.openScope() // the parameters belong to the body's scope
	if !p.accept(oRParen) {
		for {
			f.params = append(f.params, p.declare(p.expectIdent()))
			if !p.accept(oComma) {
				break
			}
		}
		p.expect(oRParen)
	}
	p.inFunction = true
	f.body = p.blockBody()
	p.inFunction = false
	p.closeScope(saved)
}

// blockBody parses "{ statements }" without opening a scope.
func (p *parser) blockBody() []*stmt {
	p.expect(oLBrace)
	var body []*stmt
	for !p.accept(oRBrace) {
		body = append(body, p.statement())
	}
	return body
}

func (p *parser) block() []*stmt {
	saved := p.openScope()
	body := p.blockBody()
	p.closeScope(saved)
	return body
}

func (p *parser) ifStatement() *stmt {
	s := &stmt{kind: sIf, line: p.next().line}
	p.expect(oLParen)
	s.expr = p.expression()
	p.expect(oRParen)
	s.body = p.block()
	if p.accept(kElse) {
		if p.peek() == kIf {
			s.orelse = []*stmt{p.ifStatement()}
		} else {
			s.orelse = p.block()
		}
	}
	return s
}

func isTarget(e *expr) bool {
	for e.kind == eIndex {
		e = e.a
	}
	return e.kind == eVar
}

func (p *parser) statement() *stmt {
	t := p.toks[p.pos]
	s := &stmt{line: t.line}
	switch t.kind {
	case kLet:
		p.pos++
		s.kind = sLet
		s.name = p.declare(p.expectIdent())
		p.expect(oAssign)
		s.expr = p.expression()
	case kPrint:
		p.pos++
		s.kind = sPrint
		s.expr = p.expression()
	case kIf:
		return p.ifStatement()
	case kWhile:
		p.pos++
		s.kind = sWhile
		p.expect(oLParen)
		s.expr = p.expression()
		p.expect(oRParen)
		p.loopDepth++
		s.body = p.block()
		p.loopDepth--
		return s
	case kBreak, kContinue:
		if p.loopDepth == 0 {
			p.fail()
		}
		p.pos++
		s.kind = sBreak
		if t.kind == kContinue {
			s.kind = sContinue
		}
	case kReturn:
		if !p.inFunction {
			p.fail()
		}
		p.pos++
		s.kind = sReturn
		if p.peek() != oSemi {
			s.expr = p.expression()
		}
	case oLBrace:
		s.kind = sBlock
		s.body = p.block()
		return s
	default:
		e := p.expression()
		if t.kind == tIdent && p.peek() == oAssign && isTarget(e) {
			p.pos++
			s.kind = sAssign
			s.target = e
			s.expr = p.expression()
		} else {
			s.kind = sExpr
			s.expr = e
		}
	}
	p.expect(oSemi)
	return s
}

func (p *parser) expression() *expr {
	e := p.and()
	for p.peek() == oOr {
		line := p.next().line
		e = &expr{kind: eOr, line: line, a: e, b: p.and()}
	}
	return e
}

func (p *parser) and() *expr {
	e := p.equality()
	for p.peek() == oAnd {
		line := p.next().line
		e = &expr{kind: eAnd, line: line, a: e, b: p.equality()}
	}
	return e
}

func (p *parser) binary(e *expr, operand func() *expr) *expr {
	t := p.next()
	return &expr{kind: eBinary, op: t.kind, line: t.line, a: e, b: operand()}
}

// Comparisons do not chain: at most one operator per level.
func (p *parser) equality() *expr {
	e := p.relation()
	if k := p.peek(); k == oEq || k == oNe {
		e = p.binary(e, p.relation)
	}
	return e
}

func (p *parser) relation() *expr {
	e := p.sum()
	if k := p.peek(); k == oLt || k == oLe || k == oGt || k == oGe {
		e = p.binary(e, p.sum)
	}
	return e
}

func (p *parser) sum() *expr {
	e := p.product()
	for k := p.peek(); k == oPlus || k == oMinus; k = p.peek() {
		e = p.binary(e, p.product)
	}
	return e
}

func (p *parser) product() *expr {
	e := p.unary()
	for k := p.peek(); k == oStar || k == oSlash || k == oPercent; k = p.peek() {
		e = p.binary(e, p.unary)
	}
	return e
}

func (p *parser) unary() *expr {
	switch p.peek() {
	case oMinus:
		return &expr{kind: eNeg, line: p.next().line, a: p.unary()}
	case oNot:
		return &expr{kind: eNot, line: p.next().line, a: p.unary()}
	}
	return p.postfix()
}

func (p *parser) postfix() *expr {
	e := p.primary()
	for p.peek() == oLBracket {
		line := p.next().line
		index := p.expression()
		p.expect(oRBracket)
		e = &expr{kind: eIndex, line: line, a: e, b: index}
	}
	return e
}

// items parses `[ args ] close`.
func (p *parser) items(close tokKind) []*expr {
	var items []*expr
	if p.accept(close) {
		return items
	}
	for {
		items = append(items, p.expression())
		if !p.accept(oComma) {
			break
		}
	}
	p.expect(close)
	return items
}

func (p *parser) primary() *expr {
	t := p.toks[p.pos]
	switch t.kind {
	case tInt:
		p.pos++
		return &expr{kind: eInt, line: t.line, value: t.value}
	case tIdent:
		p.pos++
		if p.accept(oLParen) {
			return &expr{kind: eCall, line: t.line, name: int(t.value), items: p.items(oRParen)}
		}
		return &expr{kind: eVar, line: t.line, name: int(t.value)}
	case kArray, kLen:
		p.pos++
		e := &expr{kind: eArray, line: t.line}
		if t.kind == kLen {
			e.kind = eLen
		}
		p.expect(oLParen)
		e.a = p.expression()
		p.expect(oRParen)
		return e
	case oLParen:
		p.pos++
		e := p.expression()
		p.expect(oRParen)
		return e
	case oLBracket:
		p.pos++
		return &expr{kind: eList, line: t.line, items: p.items(oRBracket)}
	}
	p.fail()
	return nil
}

// ---------------- Runtime ----------------

type array struct {
	items    []value
	printing bool // set while print is inside this array
}

type value struct {
	arr *array // nil for an integer
	num int64
}

type variable struct {
	name int
	val  value
}

type flow int

const (
	fNormal flow = iota
	fBreak
	fContinue
	fReturn
)

const hidden = -1 // name of an argument slot before the call starts

type runtimeError struct {
	line int
	kind string
}

type interp struct {
	funcs     []*function
	vars      []variable // all variables of all active calls
	frameBase int        // where the current call's variables start
	depth     int
	retVal    value
	out       *bufio.Writer
}

func fail(line int, kind string) { panic(runtimeError{line, kind}) }

func integer(n int64) value { return value{num: n} }

func boolean(b bool) value {
	if b {
		return integer(1)
	}
	return integer(0)
}

func asInt(v value, line int) int64 {
	if v.arr != nil {
		fail(line, "type error")
	}
	return v.num
}

func element(arr, index value, line int) *value {
	if arr.arr == nil || index.arr != nil {
		fail(line, "type error")
	}
	if index.num < 0 || index.num >= int64(len(arr.arr.items)) {
		fail(line, "index out of range")
	}
	return &arr.arr.items[index.num]
}

// findVar returns the slot of the variable named by an eVar in the current call.
func (in *interp) findVar(e *expr) int {
	for i := len(in.vars) - 1; i >= in.frameBase; i-- {
		if in.vars[i].name == e.name {
			return i
		}
	}
	fail(e.line, "undefined variable")
	return -1
}

func (in *interp) call(e *expr) value {
	f := in.funcs[e.name]
	if f == nil {
		fail(e.line, "undefined function")
	}
	if len(f.params) != len(e.items) {
		fail(e.line, "wrong argument count")
	}
	first := len(in.vars)
	for _, arg := range e.items {
		v := in.eval(arg)
		in.vars = append(in.vars, variable{hidden, v})
	}
	if in.depth == maxCalls {
		fail(e.line, "stack overflow")
	}
	for i, name := range f.params {
		in.vars[first+i].name = name
	}
	savedBase := in.frameBase
	in.frameBase = first
	in.depth++
	result := integer(0)
	if in.execList(f.body) == fReturn {
		result = in.retVal
	}
	in.depth--
	in.frameBase = savedBase
	in.vars = in.vars[:first]
	return result
}

func (in *interp) binary(e *expr) value {
	a, b := in.eval(e.a), in.eval(e.b)
	if e.op == oEq || e.op == oNe {
		if (a.arr == nil) != (b.arr == nil) {
			fail(e.line, "type error")
		}
		equal := a.arr == b.arr && a.num == b.num // arrays by identity: their num is always 0
		return boolean(equal == (e.op == oEq))
	}
	x, y := asInt(a, e.line), asInt(b, e.line)
	switch e.op {
	case oPlus:
		r := x + y
		if (x >= 0) == (y >= 0) && (r >= 0) != (x >= 0) {
			fail(e.line, "overflow")
		}
		return integer(r)
	case oMinus:
		r := x - y
		if (x >= 0) != (y >= 0) && (r >= 0) != (x >= 0) {
			fail(e.line, "overflow")
		}
		return integer(r)
	case oStar:
		r := x * y
		if x != 0 && (r/x != y || x == -1 && y == math.MinInt64) {
			fail(e.line, "overflow")
		}
		return integer(r)
	case oSlash, oPercent:
		if y == 0 {
			fail(e.line, "division by zero")
		}
		if e.op == oPercent {
			return integer(x % y) // Go defines MinInt64 % -1 as 0
		}
		if x == math.MinInt64 && y == -1 {
			fail(e.line, "overflow")
		}
		return integer(x / y)
	case oLt:
		return boolean(x < y)
	case oLe:
		return boolean(x <= y)
	case oGt:
		return boolean(x > y)
	default: // oGe
		return boolean(x >= y)
	}
}

func (in *interp) eval(e *expr) value {
	switch e.kind {
	case eInt:
		return integer(e.value)
	case eVar:
		return in.vars[in.findVar(e)].val
	case eCall:
		return in.call(e)
	case eArray:
		n := asInt(in.eval(e.a), e.line)
		if n < 0 {
			fail(e.line, "negative size")
		}
		return value{arr: &array{items: make([]value, n)}}
	case eLen:
		v := in.eval(e.a)
		if v.arr == nil {
			fail(e.line, "type error")
		}
		return integer(int64(len(v.arr.items)))
	case eList:
		items := make([]value, len(e.items))
		for i, item := range e.items {
			items[i] = in.eval(item)
		}
		return value{arr: &array{items: items}}
	case eIndex:
		arr := in.eval(e.a)
		index := in.eval(e.b)
		return *element(arr, index, e.line)
	case eNeg:
		x := asInt(in.eval(e.a), e.line)
		if x == math.MinInt64 {
			fail(e.line, "overflow")
		}
		return integer(-x)
	case eNot:
		return boolean(asInt(in.eval(e.a), e.line) == 0)
	case eAnd:
		if asInt(in.eval(e.a), e.line) == 0 {
			return integer(0)
		}
		return boolean(asInt(in.eval(e.b), e.line) != 0)
	case eOr:
		if asInt(in.eval(e.a), e.line) != 0 {
			return integer(1)
		}
		return boolean(asInt(in.eval(e.b), e.line) != 0)
	default: // eBinary
		return in.binary(e)
	}
}

func (in *interp) print(v value) {
	if v.arr == nil {
		in.out.Write(strconv.AppendInt(nil, v.num, 10))
		return
	}
	a := v.arr
	a.printing = true
	in.out.WriteByte('[')
	for i, item := range a.items {
		if i > 0 {
			in.out.WriteString(", ")
		}
		if item.arr != nil && item.arr.printing {
			in.out.WriteString("[...]")
		} else {
			in.print(item)
		}
	}
	in.out.WriteByte(']')
	a.printing = false
}

// execBlock runs a block in a fresh scope: its variables vanish when it ends.
func (in *interp) execBlock(body []*stmt) flow {
	mark := len(in.vars)
	f := in.execList(body)
	in.vars = in.vars[:mark]
	return f
}

func (in *interp) execList(body []*stmt) flow {
	for _, s := range body {
		if f := in.exec(s); f != fNormal {
			return f
		}
	}
	return fNormal
}

func (in *interp) exec(s *stmt) flow {
	switch s.kind {
	case sLet:
		v := in.eval(s.expr)
		in.vars = append(in.vars, variable{s.name, v})
	case sAssign:
		t := s.target
		if t.kind == eVar {
			slot := in.findVar(t)
			v := in.eval(s.expr)
			in.vars[slot].val = v
		} else {
			// Evaluating t.a finds the variable and applies all indexes but the last.
			arr := in.eval(t.a)
			index := in.eval(t.b)
			v := in.eval(s.expr)
			*element(arr, index, t.line) = v
		}
	case sExpr:
		in.eval(s.expr)
	case sPrint:
		in.print(in.eval(s.expr))
		in.out.WriteByte('\n')
	case sIf:
		if asInt(in.eval(s.expr), s.line) != 0 {
			return in.execBlock(s.body)
		}
		return in.execBlock(s.orelse)
	case sWhile:
		for asInt(in.eval(s.expr), s.line) != 0 {
			f := in.execBlock(s.body)
			if f == fBreak {
				break
			}
			if f == fReturn {
				return f
			}
		}
	case sBreak:
		return fBreak
	case sContinue:
		return fContinue
	case sReturn:
		in.retVal = integer(0)
		if s.expr != nil {
			in.retVal = in.eval(s.expr)
		}
		return fReturn
	case sBlock:
		return in.execBlock(s.body)
	}
	return fNormal
}

// parse returns the parser (holding the function table) and the top-level
// statements, or the index of the error token if the program is invalid.
func parse(toks []token, nnames int) (p *parser, program []*stmt, errPos int) {
	p = &parser{toks: toks, funcs: make([]*function, nnames)}
	defer func() {
		if r := recover(); r != nil {
			e, ok := r.(syntaxError)
			if !ok {
				panic(r)
			}
			errPos = e.pos
		}
	}()
	return p, p.program(), -1
}

// execute runs the program and returns the runtime error that stopped it, if any.
func (in *interp) execute(program []*stmt) (err *runtimeError) {
	defer func() {
		if r := recover(); r != nil {
			e, ok := r.(runtimeError)
			if !ok {
				panic(r)
			}
			err = &e
		}
	}()
	in.execList(program)
	return nil
}

func run(src []byte, out *bufio.Writer) {
	toks, nnames := lex(src)
	p, program, errPos := parse(toks, nnames)
	if errPos >= 0 {
		out.WriteString("SYNTAX ERROR line " + strconv.Itoa(toks[errPos].line) + "\n")
		return
	}
	in := &interp{funcs: p.funcs, out: out}
	if err := in.execute(program); err != nil {
		out.WriteString("RUNTIME ERROR line " + strconv.Itoa(err.line) + ": " + err.kind + "\n")
	}
}

func main() {
	src, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()
	run(src, out)
}
