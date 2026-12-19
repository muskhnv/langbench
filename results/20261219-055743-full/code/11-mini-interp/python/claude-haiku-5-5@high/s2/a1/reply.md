```python
import sys
import threading

MAXV = (1 << 63) - 1
MINV = -(1 << 63)
KEYWORDS = {'fn', 'let', 'if', 'else', 'while', 'break', 'continue', 'return',
            'print', 'array', 'len'}
LETTER = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_')
DIG = frozenset('0123456789')
IDC = LETTER | DIG
TWO = {'==', '!=', '<=', '>=', '&&', '||'}
ONE = frozenset('+-*/%<>!=()[]{},;')


class SynErr(Exception):
    def __init__(self, line):
        Exception.__init__(self)
        self.line = line


class RtErr(Exception):
    def __init__(self, line, kind):
        Exception.__init__(self)
        self.line = line
        self.kind = kind


class BreakEx(Exception):
    pass


class ContinueEx(Exception):
    pass


class RetEx(Exception):
    def __init__(self, value):
        Exception.__init__(self)
        self.value = value


class Arr:
    __slots__ = ('items',)

    def __init__(self, items):
        self.items = items


def lex(src):
    toks = []
    i = 0
    n = len(src)
    line = 1
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1
            i += 1
        elif c == ' ' or c == '\t':
            i += 1
        elif c == '#':
            j = src.find('\n', i)
            if j < 0:
                break
            i = j
        elif c in DIG:
            j = i
            while j < n and src[j] in DIG:
                j += 1
            s = src[i:j].lstrip('0') or '0'
            if len(s) > 19 or int(s) > MAXV:
                toks.append(('INVALID', None, line))
            else:
                toks.append(('INT', int(s), line))
            i = j
        elif c in LETTER:
            j = i + 1
            while j < n and src[j] in IDC:
                j += 1
            w = src[i:j]
            if w in KEYWORDS:
                toks.append((w, None, line))
            else:
                toks.append(('IDENT', w, line))
            i = j
        else:
            two = src[i:i + 2]
            if two in TWO:
                toks.append((two, None, line))
                i += 2
            elif c in ONE:
                toks.append((c, None, line))
                i += 1
            else:
                toks.append(('INVALID', None, line))
                i += 1
    return toks


class Parser:
    def __init__(self, toks):
        self.t = toks
        self.n = len(toks)
        self.p = 0
        self.funcs = set()
        self.funcdefs = {}
        self.in_func = False
        self.loop = 0
        self.scopes = [set()]

    def peek(self):
        if self.p < self.n:
            return self.t[self.p][0]
        return None

    def err(self):
        if self.p < self.n:
            raise SynErr(self.t[self.p][2])
        raise SynErr(self.t[-1][2])

    def expect(self, kind):
        if self.p < self.n and self.t[self.p][0] == kind:
            tok = self.t[self.p]
            self.p += 1
            return tok
        self.err()

    def program(self):
        stmts = []
        while self.p < self.n:
            if self.peek() == 'fn':
                self.funcdef()
            else:
                stmts.append(self.statement())
        return stmts

    def param(self, params):
        tok = self.expect('IDENT')
        if tok[1] in params:
            raise SynErr(tok[2])
        return tok[1]

    def funcdef(self):
        self.expect('fn')
        nt = self.expect('IDENT')
        name = nt[1]
        if name in self.funcs:
            raise SynErr(nt[2])
        self.funcs.add(name)
        self.expect('(')
        params = []
        if self.peek() == 'IDENT':
            params.append(self.param(params))
            while self.peek() == ',':
                self.p += 1
                params.append(self.param(params))
        self.expect(')')
        saved = (self.in_func, self.loop, self.scopes)
        self.in_func = True
        self.loop = 0
        self.scopes = []
        body = self.block_body(set(params))
        self.in_func, self.loop, self.scopes = saved
        self.funcdefs[name] = (params, body)

    def block_body(self, preset=None):
        self.expect('{')
        self.scopes.append(set() if preset is None else preset)
        stmts = []
        while self.peek() != '}':
            stmts.append(self.statement())
        self.p += 1
        self.scopes.pop()
        return stmts

    def ifstmt(self):
        tok = self.expect('if')
        self.expect('(')
        c = self.expr()
        self.expect(')')
        then = self.block_body()
        els = None
        if self.peek() == 'else':
            self.p += 1
            if self.peek() == 'if':
                els = [self.ifstmt()]
            else:
                els = self.block_body()
        return ('if', tok[2], c, then, els)

    def target_of(self, e):
        idxs = []
        while e[0] == 'index':
            idxs.append((e[1], e[3]))
            e = e[2]
        if e[0] != 'var':
            return None
        idxs.reverse()
        return (e[2], e[1], idxs)

    def statement(self):
        k = self.peek()
        if k == 'let':
            self.p += 1
            nt = self.expect('IDENT')
            if nt[1] in self.scopes[-1]:
                raise SynErr(nt[2])
            self.scopes[-1].add(nt[1])
            self.expect('=')
            e = self.expr()
            self.expect(';')
            return ('let', nt[2], nt[1], e)
        if k == 'print':
            self.p += 1
            e = self.expr()
            self.expect(';')
            return ('print', e)
        if k == 'if':
            return self.ifstmt()
        if k == 'while':
            tok = self.expect('while')
            self.expect('(')
            c = self.expr()
            self.expect(')')
            self.loop += 1
            body = self.block_body()
            self.loop -= 1
            return ('while', tok[2], c, body)
        if k == 'break' or k == 'continue':
            tok = self.t[self.p]
            if self.loop == 0:
                raise SynErr(tok[2])
            self.p += 1
            self.expect(';')
            return (k, tok[2])
        if k == 'return':
            tok = self.t[self.p]
            if not self.in_func:
                raise SynErr(tok[2])
            self.p += 1
            e = None
            if self.peek() != ';':
                e = self.expr()
            self.expect(';')
            return ('return', e)
        if k == '{':
            return ('block', self.block_body())
        e = self.expr()
        if self.peek() == '=':
            eqtok = self.t[self.p]
            tgt = self.target_of(e)
            if tgt is None:
                raise SynErr(eqtok[2])
            self.p += 1
            rhs = self.expr()
            self.expect(';')
            name, nline, idxs = tgt
            return ('assign', nline, name, idxs, rhs)
        self.expect(';')
        return ('expr', e)

    def expr(self):
        left = self.and_()
        while self.peek() == '||':
            tok = self.t[self.p]
            self.p += 1
            right = self.and_()
            left = ('or', tok[2], left, right)
        return left

    def and_(self):
        left = self.equality()
        while self.peek() == '&&':
            tok = self.t[self.p]
            self.p += 1
            right = self.equality()
            left = ('and', tok[2], left, right)
        return left

    def equality(self):
        left = self.relation()
        if self.peek() in ('==', '!='):
            tok = self.t[self.p]
            self.p += 1
            right = self.relation()
            left = ('bin', tok[2], tok[0], left, right)
        return left

    def relation(self):
        left = self.sum_()
        if self.peek() in ('<', '<=', '>', '>='):
            tok = self.t[self.p]
            self.p += 1
            right = self.sum_()
            left = ('bin', tok[2], tok[0], left, right)
        return left

    def sum_(self):
        left = self.product()
        while self.peek() in ('+', '-'):
            tok = self.t[self.p]
            self.p += 1
            right = self.product()
            left = ('bin', tok[2], tok[0], left, right)
        return left

    def product(self):
        left = self.unary()
        while self.peek() in ('*', '/', '%'):
            tok = self.t[self.p]
            self.p += 1
            right = self.unary()
            left = ('bin', tok[2], tok[0], left, right)
        return left

    def unary(self):
        k = self.peek()
        if k == '-' or k == '!':
            tok = self.t[self.p]
            self.p += 1
            operand = self.unary()
            return ('neg' if k == '-' else 'not', tok[2], operand)
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while self.peek() == '[':
            tok = self.t[self.p]
            self.p += 1
            idx = self.expr()
            self.expect(']')
            node = ('index', tok[2], node, idx)
        return node

    def args(self, closer):
        lst = []
        if self.peek() != closer:
            lst.append(self.expr())
            while self.peek() == ',':
                self.p += 1
                lst.append(self.expr())
        self.expect(closer)
        return lst

    def primary(self):
        if self.p >= self.n:
            self.err()
        tok = self.t[self.p]
        k = tok[0]
        if k == 'INT':
            self.p += 1
            return ('int', tok[1])
        if k == 'IDENT':
            self.p += 1
            if self.peek() == '(':
                self.p += 1
                a = self.args(')')
                return ('call', tok[2], tok[1], a)
            return ('var', tok[2], tok[1])
        if k == 'array' or k == 'len':
            self.p += 1
            self.expect('(')
            e = self.expr()
            self.expect(')')
            return (k, tok[2], e)
        if k == '(':
            self.p += 1
            e = self.expr()
            self.expect(')')
            return ('paren', e)
        if k == '[':
            self.p += 1
            a = self.args(']')
            return ('arr', tok[2], a)
        self.err()


def fmt_arr(a, stack):
    key = id(a)
    if key in stack:
        return '[...]'
    stack.add(key)
    parts = []
    for x in a.items:
        if isinstance(x, int):
            parts.append(str(x))
        else:
            parts.append(fmt_arr(x, stack))
    stack.discard(key)
    return '[' + ', '.join(parts) + ']'


def fmt(v):
    if isinstance(v, int):
        return str(v)
    return fmt_arr(v, set())


def index_get(a, i, line):
    if not isinstance(a, Arr) or not isinstance(i, int):
        raise RtErr(line, 'type error')
    if not (0 <= i < len(a.items)):
        raise RtErr(line, 'index out of range')
    return a.items[i]


def binop(op, a, b, line):
    if op == '==' or op == '!=':
        if isinstance(a, int) and isinstance(b, int):
            eq = (a == b)
        elif isinstance(a, Arr) and isinstance(b, Arr):
            eq = (a is b)
        else:
            raise RtErr(line, 'type error')
        return 1 if eq == (op == '==') else 0
    if not (isinstance(a, int) and isinstance(b, int)):
        raise RtErr(line, 'type error')
    if op == '+':
        r = a + b
    elif op == '-':
        r = a - b
    elif op == '*':
        r = a * b
    elif op == '/':
        if b == 0:
            raise RtErr(line, 'division by zero')
        q = abs(a) // abs(b)
        r = -q if ((a < 0) != (b < 0)) else q
    elif op == '%':
        if b == 0:
            raise RtErr(line, 'division by zero')
        r = abs(a) % abs(b)
        if a < 0:
            r = -r
        return r
    elif op == '<':
        return 1 if a < b else 0
    elif op == '<=':
        return 1 if a <= b else 0
    elif op == '>':
        return 1 if a > b else 0
    else:
        return 1 if a >= b else 0
    if r > MAXV or r < MINV:
        raise RtErr(line, 'overflow')
    return r


class Interp:
    def __init__(self, funcs):
        self.funcs = funcs
        self.scopes = [{}]
        self.out = []
        self.depth = 0

    def find(self, name, line):
        for d in reversed(self.scopes):
            if name in d:
                return d
        raise RtErr(line, 'undefined variable')

    def run_block(self, stmts):
        self.scopes.append({})
        try:
            for s in stmts:
                self.run(s)
        finally:
            self.scopes.pop()

    def assign(self, s):
        _, line, name, idxs, rhs = s
        d = self.find(name, line)
        if not idxs:
            v = self.ev(rhs)
            d[name] = v
            return
        cur = d[name]
        for lb, ie in idxs[:-1]:
            i = self.ev(ie)
            cur = index_get(cur, i, lb)
        lb, ie = idxs[-1]
        ik = self.ev(ie)
        v = self.ev(rhs)
        if not isinstance(cur, Arr):
            raise RtErr(lb, 'type error')
        if not isinstance(ik, int):
            raise RtErr(lb, 'type error')
        if not (0 <= ik < len(cur.items)):
            raise RtErr(lb, 'index out of range')
        cur.items[ik] = v

    def run_while(self, s):
        line, cond, body = s[1], s[2], s[3]
        while True:
            c = self.ev(cond)
            if not isinstance(c, int):
                raise RtErr(line, 'type error')
            if c == 0:
                break
            try:
                self.run_block(body)
            except BreakEx:
                break
            except ContinueEx:
                continue

    def run(self, s):
        k = s[0]
        if k == 'expr':
            self.ev(s[1])
        elif k == 'let':
            v = self.ev(s[3])
            self.scopes[-1][s[2]] = v
        elif k == 'assign':
            self.assign(s)
        elif k == 'print':
            v = self.ev(s[1])
            self.out.append(fmt(v) + '\n')
        elif k == 'if':
            c = self.ev(s[2])
            if not isinstance(c, int):
                raise RtErr(s[1], 'type error')
            if c != 0:
                self.run_block(s[3])
            elif s[4] is not None:
                self.run_block(s[4])
        elif k == 'while':
            self.run_while(s)
        elif k == 'break':
            raise BreakEx()
        elif k == 'continue':
            raise ContinueEx()
        elif k == 'return':
            v = 0 if s[1] is None else self.ev(s[1])
            raise RetEx(v)
        elif k == 'block':
            self.run_block(s[1])

    def call(self, e):
        name = e[2]
        line = e[1]
        args = e[3]
        f = self.funcs.get(name)
        if f is None:
            raise RtErr(line, 'undefined function')
        params, body = f
        if len(args) != len(params):
            raise RtErr(line, 'wrong argument count')
        vals = [self.ev(a) for a in args]
        if self.depth >= 1000:
            raise RtErr(line, 'stack overflow')
        self.depth += 1
        saved = self.scopes
        self.scopes = [dict(zip(params, vals))]
        try:
            for s in body:
                self.run(s)
            return 0
        except RetEx as r:
            return r.value
        finally:
            self.scopes = saved
            self.depth -= 1

    def ev(self, e):
        k = e[0]
        if k == 'int':
            return e[1]
        if k == 'var':
            name = e[2]
            return self.find(name, e[1])[name]
        if k == 'bin':
            a = self.ev(e[3])
            b = self.ev(e[4])
            return binop(e[2], a, b, e[1])
        if k == 'index':
            a = self.ev(e[2])
            i = self.ev(e[3])
            return index_get(a, i, e[1])
        if k == 'call':
            return self.call(e)
        if k == 'and':
            a = self.ev(e[2])
            if not isinstance(a, int):
                raise RtErr(e[1], 'type error')
            if a == 0:
                return 0
            b = self.ev(e[3])
            if not isinstance(b, int):
                raise RtErr(e[1], 'type error')
            return 1 if b != 0 else 0
        if k == 'or':
            a = self.ev(e[2])
            if not isinstance(a, int):
                raise RtErr(e[1], 'type error')
            if a != 0:
                return 1
            b = self.ev(e[3])
            if not isinstance(b, int):
                raise RtErr(e[1], 'type error')
            return 1 if b != 0 else 0
        if k == 'neg':
            a = self.ev(e[2])
            if not isinstance(a, int):
                raise RtErr(e[1], 'type error')
            r = -a
            if r > MAXV:
                raise RtErr(e[1], 'overflow')
            return r
        if k == 'not':
            a = self.ev(e[2])
            if not isinstance(a, int):
                raise RtErr(e[1], 'type error')
            return 1 if a == 0 else 0
        if k == 'paren':
            return self.ev(e[1])
        if k == 'arr':
            return Arr([self.ev(x) for x in e[2]])
        if k == 'array':
            v = self.ev(e[2])
            if not isinstance(v, int):
                raise RtErr(e[1], 'type error')
            if v < 0:
                raise RtErr(e[1], 'negative size')
            return Arr([0] * v)
        if k == 'len':
            v = self.ev(e[2])
            if not isinstance(v, Arr):
                raise RtErr(e[1], 'type error')
            return len(v.items)
        raise RtErr(e[1], 'type error')


def main():
    src = sys.stdin.buffer.read().decode('latin-1')
    toks = lex(src)
    parser = Parser(toks)
    try:
        stmts = parser.program()
    except SynErr as e:
        sys.stdout.write("SYNTAX ERROR line %d\n" % e.line)
        return
    interp = Interp(parser.funcdefs)
    try:
        for s in stmts:
            interp.run(s)
    except RtErr as e:
        interp.out.append("RUNTIME ERROR line %d: %s\n" % (e.line, e.kind))
    sys.stdout.write(''.join(interp.out))
    sys.stdout.flush()


if __name__ == '__main__':
    sys.setrecursionlimit(1000000)
    try:
        threading.stack_size(256 * 1024 * 1024)
    except Exception:
        pass
    th = threading.Thread(target=main)
    th.start()
    th.join()
    sys.exit(0)
```