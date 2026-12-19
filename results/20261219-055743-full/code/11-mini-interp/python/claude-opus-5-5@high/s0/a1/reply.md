The program has three stages: a lexer, a parser that also enforces the static rules, and a tree-walking interpreter built from closures.

**Syntax errors.** The grammar is LL(1), so a recursive-descent parser fails exactly at the first token that cannot extend a valid program.
- Static-rule violations are checked at the moment the offending token is consumed: a misplaced `break`/`continue`/`return`, a duplicate function or parameter, or a duplicate `let` in the same block.
- When the lexer meets an invalid token, it emits it and stops lexing. Since that token matches nothing, the parser errors there unless an earlier token already failed.
- The end-of-input token carries the line of the last real token. This covers programs that end too early.

**Assignment.** The statement is first parsed as an expression. If the next token is `=`, the parsed expression must be a bare variable followed only by `[...]` indexes, with no parentheses. Otherwise the error is at the `=`.

**Runtime.**
- Each function call gets its own list of scope dictionaries. Each block entry pushes a new dictionary and pops it when the block ends.
- `break`, `continue` and `return` are passed back as return-value signals rather than exceptions.
- A runtime error raises an exception carrying the line and kind. The output collected so far is printed, followed by the error line.

**Recursion.** Up to 1000 nested calls means deep Python recursion. The interpreter therefore runs in a thread with a large stack and a raised recursion limit.

```python
import sys, threading, operator

MAXI = (1 << 63) - 1
MINI = -(1 << 63)
TE = 'type error'
IOR = 'index out of range'


class SynErr(Exception):
    def __init__(s, line):
        s.line = line


class RErr(Exception):
    def __init__(s, line, kind):
        s.line = line
        s.kind = kind


KW = {'fn', 'let', 'if', 'else', 'while', 'break', 'continue', 'return', 'print', 'array', 'len'}
TWO = {'==', '!=', '<=', '>=', '&&', '||'}
ONE = set('+-*/%<>!=()[]{},;')
DIG = set('0123456789')
IDS = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_')
IDC = IDS | DIG


def lex(src):
    toks = []
    i = 0
    n = len(src)
    line = 1
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1; i += 1; continue
        if c in ' \t\r':
            i += 1; continue
        if c == '#':
            while i < n and src[i] != '\n':
                i += 1
            continue
        if c in DIG:
            j = i
            while j < n and src[j] in DIG:
                j += 1
            v = int(src[i:j])
            if v > MAXI:
                toks.append(('INV', None, line)); break
            toks.append(('int', v, line)); i = j; continue
        if c in IDS:
            j = i
            while j < n and src[j] in IDC:
                j += 1
            w = src[i:j]
            toks.append((w if w in KW else 'id', w, line)); i = j; continue
        two = src[i:i + 2]
        if two in TWO:
            toks.append((two, None, line)); i += 2; continue
        if c in ONE:
            toks.append((c, None, line)); i += 1; continue
        toks.append(('INV', None, line)); break
    last = toks[-1][2] if toks else 1
    toks.append(('EOF', None, last))
    return toks


def istarget(e):
    while e[0] == 'index':
        e = e[1]
    return e[0] == 'var'


class Parser:
    def __init__(self, toks):
        self.t = toks; self.p = 0; self.loop = 0; self.infunc = False; self.funcs = {}

    def peek(self):
        return self.t[self.p][0]

    def adv(self):
        tok = self.t[self.p]; self.p += 1; return tok

    def err(self):
        raise SynErr(self.t[self.p][2])

    def expect(self, k):
        tok = self.t[self.p]
        if tok[0] != k:
            raise SynErr(tok[2])
        self.p += 1
        return tok

    def program(self):
        top = set(); stmts = []
        while self.peek() != 'EOF':
            if self.peek() == 'fn':
                self.funcdef()
            else:
                stmts.append(self.statement(top))
        return stmts

    def funcdef(self):
        self.adv()
        nt = self.expect('id')
        if nt[1] in self.funcs:
            raise SynErr(nt[2])
        self.funcs[nt[1]] = None
        self.expect('(')
        params = []
        if self.peek() != ')':
            pt = self.expect('id'); params.append(pt[1])
            while self.peek() == ',':
                self.adv()
                pt = self.expect('id')
                if pt[1] in params:
                    raise SynErr(pt[2])
                params.append(pt[1])
        self.expect(')')
        self.infunc = True
        self.loop = 0
        body = self.block(set(params))
        self.infunc = False
        self.funcs[nt[1]] = (params, body)

    def block(self, lets):
        self.expect('{')
        stmts = []
        while self.peek() != '}':
            stmts.append(self.statement(lets))
        self.adv()
        return ('block', stmts)

    def ifstmt(self):
        t = self.expect('if')
        self.expect('(')
        c = self.expr()
        self.expect(')')
        b = self.block(set())
        els = None
        if self.peek() == 'else':
            self.adv()
            if self.peek() == 'if':
                els = self.ifstmt()
            elif self.peek() == '{':
                els = self.block(set())
            else:
                self.err()
        return ('if', t[2], c, b, els)

    def statement(self, lets):
        tok = self.t[self.p]
        k = tok[0]
        if k == 'let':
            self.adv()
            nt = self.expect('id')
            if nt[1] in lets:
                raise SynErr(nt[2])
            lets.add(nt[1])
            self.expect('=')
            e = self.expr()
            self.expect(';')
            return ('let', nt[1], e)
        if k == 'print':
            self.adv()
            e = self.expr()
            self.expect(';')
            return ('print', e)
        if k == 'if':
            return self.ifstmt()
        if k == 'while':
            self.adv()
            self.expect('(')
            c = self.expr()
            self.expect(')')
            self.loop += 1
            b = self.block(set())
            self.loop -= 1
            return ('while', tok[2], c, b)
        if k == 'break' or k == 'continue':
            if self.loop == 0:
                raise SynErr(tok[2])
            self.adv()
            self.expect(';')
            return (k,)
        if k == 'return':
            if not self.infunc:
                raise SynErr(tok[2])
            self.adv()
            if self.peek() == ';':
                self.adv()
                return ('return', None)
            e = self.expr()
            self.expect(';')
            return ('return', e)
        if k == '{':
            return self.block(set())
        e = self.expr()
        if self.peek() == '=':
            if not istarget(e):
                self.err()
            self.adv()
            v = self.expr()
            self.expect(';')
            idx = []
            while e[0] == 'index':
                idx.append((e[2], e[3])); e = e[1]
            idx.reverse()
            return ('assign', e[1], e[2], idx, v)
        self.expect(';')
        return ('expr', e)

    def expr(self):
        l = self.and_()
        while self.peek() == '||':
            t = self.adv()
            r = self.and_()
            l = ('or', l, r, t[2])
        return l

    def and_(self):
        l = self.equality()
        while self.peek() == '&&':
            t = self.adv()
            r = self.equality()
            l = ('and', l, r, t[2])
        return l

    def equality(self):
        l = self.relation()
        if self.peek() in ('==', '!='):
            t = self.adv()
            r = self.relation()
            l = ('bin', t[0], l, r, t[2])
        return l

    def relation(self):
        l = self.sum()
        if self.peek() in ('<', '<=', '>', '>='):
            t = self.adv()
            r = self.sum()
            l = ('bin', t[0], l, r, t[2])
        return l

    def sum(self):
        l = self.product()
        while self.peek() in ('+', '-'):
            t = self.adv()
            r = self.product()
            l = ('bin', t[0], l, r, t[2])
        return l

    def product(self):
        l = self.unary()
        while self.peek() in ('*', '/', '%'):
            t = self.adv()
            r = self.unary()
            l = ('bin', t[0], l, r, t[2])
        return l

    def unary(self):
        if self.peek() in ('-', '!'):
            t = self.adv()
            o = self.unary()
            return ('unary', t[0], o, t[2])
        return self.postfix()

    def postfix(self):
        p = self.primary()
        while self.peek() == '[':
            t = self.adv()
            i = self.expr()
            self.expect(']')
            p = ('index', p, i, t[2])
        return p

    def args(self, close):
        if self.peek() == close:
            self.adv()
            return []
        a = [self.expr()]
        while self.peek() == ',':
            self.adv()
            a.append(self.expr())
        self.expect(close)
        return a

    def primary(self):
        tok = self.t[self.p]
        k = tok[0]
        if k == 'int':
            self.adv()
            return ('int', tok[1])
        if k == 'id':
            self.adv()
            if self.peek() == '(':
                self.adv()
                a = self.args(')')
                return ('call', tok[1], tok[2], a)
            return ('var', tok[1], tok[2])
        if k == 'array' or k == 'len':
            self.adv()
            self.expect('(')
            e = self.expr()
            self.expect(')')
            return (k, tok[2], e)
        if k == '(':
            self.adv()
            e = self.expr()
            self.expect(')')
            return ('paren', e)
        if k == '[':
            self.adv()
            a = self.args(']')
            return ('list', a)
        raise SynErr(tok[2])


FUNCS = {}
DEPTH = [0]
OUT = []
BRK = object()
CONT = object()

CMPS = {'<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge}


def mk_bin(op, l, r, line):
    if op == '+':
        def f(env):
            a = l(env); b = r(env)
            if type(a) is not int or type(b) is not int:
                raise RErr(line, TE)
            c = a + b
            if MINI <= c <= MAXI:
                return c
            raise RErr(line, 'overflow')
        return f
    if op == '-':
        def f(env):
            a = l(env); b = r(env)
            if type(a) is not int or type(b) is not int:
                raise RErr(line, TE)
            c = a - b
            if MINI <= c <= MAXI:
                return c
            raise RErr(line, 'overflow')
        return f
    if op == '*':
        def f(env):
            a = l(env); b = r(env)
            if type(a) is not int or type(b) is not int:
                raise RErr(line, TE)
            c = a * b
            if MINI <= c <= MAXI:
                return c
            raise RErr(line, 'overflow')
        return f
    if op == '/' or op == '%':
        ismod = op == '%'

        def f(env):
            a = l(env); b = r(env)
            if type(a) is not int or type(b) is not int:
                raise RErr(line, TE)
            if b == 0:
                raise RErr(line, 'division by zero')
            q = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                q = -q
            if ismod:
                return a - q * b
            if q > MAXI:
                raise RErr(line, 'overflow')
            return q
        return f
    if op == '==' or op == '!=':
        eq = op == '=='

        def f(env):
            a = l(env); b = r(env)
            ta = type(a) is int; tb = type(b) is int
            if ta and tb:
                res = a == b
            elif ta or tb:
                raise RErr(line, TE)
            else:
                res = a is b
            if not eq:
                res = not res
            return 1 if res else 0
        return f
    cmp = CMPS[op]

    def f(env):
        a = l(env); b = r(env)
        if type(a) is not int or type(b) is not int:
            raise RErr(line, TE)
        return 1 if cmp(a, b) else 0
    return f


def cexpr(n):
    k = n[0]
    if k == 'int':
        v = n[1]
        return lambda env: v
    if k == 'paren':
        return cexpr(n[1])
    if k == 'var':
        name = n[1]; line = n[2]

        def f(env):
            for d in reversed(env):
                if name in d:
                    return d[name]
            raise RErr(line, 'undefined variable')
        return f
    if k == 'bin':
        return mk_bin(n[1], cexpr(n[2]), cexpr(n[3]), n[4])
    if k == 'and':
        l = cexpr(n[1]); r = cexpr(n[2]); line = n[3]

        def f(env):
            a = l(env)
            if type(a) is not int:
                raise RErr(line, TE)
            if a == 0:
                return 0
            b = r(env)
            if type(b) is not int:
                raise RErr(line, TE)
            return 1 if b else 0
        return f
    if k == 'or':
        l = cexpr(n[1]); r = cexpr(n[2]); line = n[3]

        def f(env):
            a = l(env)
            if type(a) is not int:
                raise RErr(line, TE)
            if a != 0:
                return 1
            b = r(env)
            if type(b) is not int:
                raise RErr(line, TE)
            return 1 if b else 0
        return f
    if k == 'unary':
        o = cexpr(n[2]); line = n[3]
        if n[1] == '-':
            def f(env):
                a = o(env)
                if type(a) is not int:
                    raise RErr(line, TE)
                if a == MINI:
                    raise RErr(line, 'overflow')
                return -a
        else:
            def f(env):
                a = o(env)
                if type(a) is not int:
                    raise RErr(line, TE)
                return 1 if a == 0 else 0
        return f
    if k == 'index':
        b = cexpr(n[1]); ix = cexpr(n[2]); line = n[3]

        def f(env):
            a = b(env); i = ix(env)
            if type(a) is not list or type(i) is not int:
                raise RErr(line, TE)
            if i < 0 or i >= len(a):
                raise RErr(line, IOR)
            return a[i]
        return f
    if k == 'list':
        els = [cexpr(x) for x in n[1]]
        return lambda env: [e(env) for e in els]
    if k == 'array':
        line = n[1]; e = cexpr(n[2])

        def f(env):
            v = e(env)
            if type(v) is not int:
                raise RErr(line, TE)
            if v < 0:
                raise RErr(line, 'negative size')
            return [0] * v
        return f
    if k == 'len':
        line = n[1]; e = cexpr(n[2])

        def f(env):
            v = e(env)
            if type(v) is not list:
                raise RErr(line, TE)
            return len(v)
        return f
    if k == 'call':
        name = n[1]; line = n[2]
        cargs = [cexpr(a) for a in n[3]]; na = len(cargs)

        def f(env):
            fd = FUNCS.get(name)
            if fd is None:
                raise RErr(line, 'undefined function')
            params, body = fd
            if len(params) != na:
                raise RErr(line, 'wrong argument count')
            vals = [a(env) for a in cargs]
            if DEPTH[0] >= 1000:
                raise RErr(line, 'stack overflow')
            DEPTH[0] += 1
            ne = [dict(zip(params, vals))]
            for s in body:
                r = s(ne)
                if r is not None:
                    DEPTH[0] -= 1
                    return r[0]
            DEPTH[0] -= 1
            return 0
        return f
    raise Exception('bad node')


def fmt(v, stack):
    if type(v) is int:
        return str(v)
    i = id(v)
    if i in stack:
        return '[...]'
    stack.add(i)
    s = '[' + ', '.join([fmt(x, stack) for x in v]) + ']'
    stack.discard(i)
    return s


def cstmt(n):
    k = n[0]
    if k == 'block':
        cs = [cstmt(s) for s in n[1]]

        def blk(env):
            env.append({})
            for s in cs:
                r = s(env)
                if r is not None:
                    env.pop()
                    return r
            env.pop()
            return None
        return blk
    if k == 'let':
        name = n[1]; e = cexpr(n[2])

        def f(env):
            v = e(env)
            env[-1][name] = v
        return f
    if k == 'print':
        e = cexpr(n[1])

        def f(env):
            OUT.append(fmt(e(env), set()))
        return f
    if k == 'expr':
        e = cexpr(n[1])

        def f(env):
            e(env)
        return f
    if k == 'if':
        line = n[1]; c = cexpr(n[2]); th = cstmt(n[3])
        el = cstmt(n[4]) if n[4] is not None else None

        def f(env):
            v = c(env)
            if type(v) is not int:
                raise RErr(line, TE)
            if v != 0:
                return th(env)
            if el is not None:
                return el(env)
            return None
        return f
    if k == 'while':
        line = n[1]; c = cexpr(n[2]); body = cstmt(n[3])

        def f(env):
            while True:
                v = c(env)
                if type(v) is not int:
                    raise RErr(line, TE)
                if v == 0:
                    break
                r = body(env)
                if r is not None:
                    if r is BRK:
                        break
                    if r is CONT:
                        continue
                    return r
            return None
        return f
    if k == 'break':
        return lambda env: BRK
    if k == 'continue':
        return lambda env: CONT
    if k == 'return':
        if n[1] is None:
            return lambda env: (0,)
        e = cexpr(n[1])
        return lambda env: (e(env),)
    if k == 'assign':
        _, name, nline, idxs, ex = n
        ce = cexpr(ex)
        if not idxs:
            def f(env):
                for d in reversed(env):
                    if name in d:
                        break
                else:
                    raise RErr(nline, 'undefined variable')
                d[name] = ce(env)
            return f
        pre = [(cexpr(x), ln) for x, ln in idxs[:-1]]
        lastc = cexpr(idxs[-1][0]); lastl = idxs[-1][1]

        def f(env):
            for d in reversed(env):
                if name in d:
                    break
            else:
                raise RErr(nline, 'undefined variable')
            cur = d[name]
            for ic, ln in pre:
                i = ic(env)
                if type(cur) is not list or type(i) is not int:
                    raise RErr(ln, TE)
                if i < 0 or i >= len(cur):
                    raise RErr(ln, IOR)
                cur = cur[i]
            i = lastc(env)
            v = ce(env)
            if type(cur) is not list or type(i) is not int:
                raise RErr(lastl, TE)
            if i < 0 or i >= len(cur):
                raise RErr(lastl, IOR)
            cur[i] = v
        return f
    raise Exception('bad stmt')


def main():
    src = sys.stdin.read()
    toks = lex(src)
    p = Parser(toks)
    try:
        stmts = p.program()
    except SynErr as e:
        sys.stdout.write("SYNTAX ERROR line %d\n" % e.line)
        return
    for name, (params, body) in p.funcs.items():
        FUNCS[name] = (params, [cstmt(s) for s in body[1]])
    top = [cstmt(s) for s in stmts]
    env = [{}]
    try:
        for s in top:
            s(env)
    except RErr as e:
        OUT.append("RUNTIME ERROR line %d: %s" % (e.line, e.kind))
    if OUT:
        sys.stdout.write('\n'.join(OUT) + '\n')


sys.setrecursionlimit(1000000)
threading.stack_size(512 * 1024 * 1024)
th = threading.Thread(target=main)
th.start()
th.join()
sys.stdout.flush()
```