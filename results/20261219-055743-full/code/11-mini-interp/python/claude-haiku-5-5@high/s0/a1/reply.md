```python
import sys, threading

MAXV = 9223372036854775807
MINV = -9223372036854775808
KEYWORDS = frozenset(['fn', 'let', 'if', 'else', 'while', 'break', 'continue',
                      'return', 'print', 'array', 'len'])
OPS2 = frozenset(['==', '!=', '<=', '>=', '&&', '||'])
OPS1 = frozenset('+-*/%<>!=()[]{},;')


class SynErr(Exception):
    def __init__(self, line):
        self.line = line


class RErr(Exception):
    def __init__(self, line, kind):
        self.line = line
        self.kind = kind


class Arr:
    __slots__ = ('items',)

    def __init__(self, items):
        self.items = items


class BreakSig(Exception):
    pass


class ContSig(Exception):
    pass


class RetSig(Exception):
    def __init__(self, v):
        self.v = v


FUNCS = {}
OUT = []
DEPTH = [0]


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
        elif c == ' ' or c == '\t' or c == '\r':
            i += 1
        elif c == '#':
            j = src.find('\n', i)
            i = n if j < 0 else j
        elif '0' <= c <= '9':
            j = i
            while j < n and '0' <= src[j] <= '9':
                j += 1
            s = src[i:j].lstrip('0')
            if len(s) > 19 or (len(s) == 19 and s > '9223372036854775807'):
                toks.append(('INVALID', None, line))
                break
            toks.append(('INT', int(s) if s else 0, line))
            i = j
        elif ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_':
            j = i + 1
            while j < n:
                d = src[j]
                if ('a' <= d <= 'z') or ('A' <= d <= 'Z') or ('0' <= d <= '9') or d == '_':
                    j += 1
                else:
                    break
            w = src[i:j]
            if w in KEYWORDS:
                toks.append((w, w, line))
            else:
                toks.append(('IDENT', w, line))
            i = j
        else:
            two = src[i:i + 2]
            if two in OPS2:
                toks.append((two, two, line))
                i += 2
            elif c in OPS1:
                toks.append((c, c, line))
                i += 1
            else:
                toks.append(('INVALID', None, line))
                break
    return toks


class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.n = len(toks)
        self.p = 0
        self.eofline = toks[-1][2] if toks else 1
        self.loop = 0
        self.infn = False
        self.blocks = [set()]
        self.fnames = set()

    def peek(self):
        if self.p < self.n:
            return self.toks[self.p]
        return ('EOF', None, self.eofline)

    def adv(self):
        t = self.peek()
        self.p += 1
        return t

    def expect(self, kind):
        t = self.peek()
        if t[0] != kind:
            raise SynErr(t[2])
        self.p += 1
        return t

    def program(self):
        funcs = {}
        stmts = []
        while self.peek()[0] != 'EOF':
            if self.peek()[0] == 'fn':
                name, params, body = self.funcdef()
                funcs[name] = (params, body)
            else:
                stmts.append(self.stmt())
        return funcs, stmts

    def funcdef(self):
        self.expect('fn')
        nt = self.expect('IDENT')
        if nt[1] in self.fnames:
            raise SynErr(nt[2])
        self.fnames.add(nt[1])
        self.expect('(')
        params = []
        pset = set()
        if self.peek()[0] == 'IDENT':
            while True:
                pt = self.expect('IDENT')
                if pt[1] in pset:
                    raise SynErr(pt[2])
                pset.add(pt[1])
                params.append(pt[1])
                if self.peek()[0] == ',':
                    self.adv()
                    continue
                break
        self.expect(')')
        top = self.blocks
        self.loop = 0
        self.infn = True
        self.blocks = [set(pset)]
        body = self.block(newscope=False)
        self.blocks = top
        self.loop = 0
        self.infn = False
        return nt[1], params, body

    def block(self, newscope=True):
        self.expect('{')
        if newscope:
            self.blocks.append(set())
        stmts = []
        while self.peek()[0] != '}':
            stmts.append(self.stmt())
        self.expect('}')
        if newscope:
            self.blocks.pop()
        return stmts

    def target(self, first, e, eq):
        idxs = []
        node = e
        while node[0] == 'index':
            idxs.append((node[1], node[3]))
            node = node[2]
        if node[0] != 'var' or first[0] != 'IDENT':
            raise SynErr(eq[2])
        idxs.reverse()
        return node, idxs

    def stmt(self):
        t = self.peek()
        k = t[0]
        if k == 'let':
            self.adv()
            nt = self.expect('IDENT')
            if nt[1] in self.blocks[-1]:
                raise SynErr(nt[2])
            self.expect('=')
            e = self.expr()
            self.expect(';')
            self.blocks[-1].add(nt[1])
            return ('let', nt[2], nt[1], e)
        if k == 'print':
            self.adv()
            e = self.expr()
            self.expect(';')
            return ('print', t[2], e)
        if k == 'if':
            return self.ifstmt()
        if k == 'while':
            self.adv()
            self.expect('(')
            c = self.expr()
            self.expect(')')
            self.loop += 1
            body = self.block()
            self.loop -= 1
            return ('while', t[2], c, body)
        if k == 'break' or k == 'continue':
            self.adv()
            if self.loop == 0:
                raise SynErr(t[2])
            self.expect(';')
            return (k, t[2])
        if k == 'return':
            self.adv()
            if not self.infn:
                raise SynErr(t[2])
            e = None
            if self.peek()[0] != ';':
                e = self.expr()
            self.expect(';')
            return ('return', t[2], e)
        if k == '{':
            return ('block', self.block())
        e = self.expr()
        if self.peek()[0] == '=':
            eq = self.adv()
            node, idxs = self.target(t, e, eq)
            v = self.expr()
            self.expect(';')
            return ('assign', node[1], node[2], idxs, v)
        self.expect(';')
        return ('expr', e)

    def ifstmt(self):
        t = self.adv()
        self.expect('(')
        c = self.expr()
        self.expect(')')
        then = self.block()
        els = None
        if self.peek()[0] == 'else':
            self.adv()
            if self.peek()[0] == 'if':
                els = [self.ifstmt()]
            else:
                els = self.block()
        return ('if', t[2], c, then, els)

    def expr(self):
        e = self.andx()
        while self.peek()[0] == '||':
            t = self.adv()
            r = self.andx()
            e = ('or', t[2], e, r)
        return e

    def andx(self):
        e = self.eqx()
        while self.peek()[0] == '&&':
            t = self.adv()
            r = self.eqx()
            e = ('and', t[2], e, r)
        return e

    def eqx(self):
        e = self.relx()
        if self.peek()[0] in ('==', '!='):
            t = self.adv()
            r = self.relx()
            e = ('bin', t[2], t[0], e, r)
        return e

    def relx(self):
        e = self.sumx()
        if self.peek()[0] in ('<', '<=', '>', '>='):
            t = self.adv()
            r = self.sumx()
            e = ('bin', t[2], t[0], e, r)
        return e

    def sumx(self):
        e = self.prodx()
        while self.peek()[0] in ('+', '-'):
            t = self.adv()
            r = self.prodx()
            e = ('bin', t[2], t[0], e, r)
        return e

    def prodx(self):
        e = self.unary()
        while self.peek()[0] in ('*', '/', '%'):
            t = self.adv()
            r = self.unary()
            e = ('bin', t[2], t[0], e, r)
        return e

    def unary(self):
        t = self.peek()
        if t[0] == '-':
            self.adv()
            e = self.unary()
            return ('neg', t[2], e)
        if t[0] == '!':
            self.adv()
            e = self.unary()
            return ('not', t[2], e)
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while self.peek()[0] == '[':
            t = self.adv()
            i = self.expr()
            self.expect(']')
            e = ('index', t[2], e, i)
        return e

    def arglist(self, close):
        items = []
        if self.peek()[0] != close:
            items.append(self.expr())
            while self.peek()[0] == ',':
                self.adv()
                items.append(self.expr())
        self.expect(close)
        return items

    def primary(self):
        t = self.peek()
        k = t[0]
        if k == 'INT':
            self.adv()
            return ('int', t[2], t[1])
        if k == 'IDENT':
            self.adv()
            if self.peek()[0] == '(':
                self.adv()
                args = self.arglist(')')
                return ('call', t[2], t[1], args)
            return ('var', t[2], t[1])
        if k == 'array' or k == 'len':
            self.adv()
            self.expect('(')
            e = self.expr()
            self.expect(')')
            return (k, t[2], e)
        if k == '(':
            self.adv()
            e = self.expr()
            self.expect(')')
            return e
        if k == '[':
            self.adv()
            args = self.arglist(']')
            return ('arrlit', t[2], args)
        raise SynErr(t[2])


def fmt(v, active):
    if type(v) is int:
        return str(v)
    k = id(v)
    if k in active:
        return '[...]'
    active.add(k)
    s = '[' + ', '.join([fmt(x, active) for x in v.items]) + ']'
    active.discard(k)
    return s


def tdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def binop(op, a, b, line):
    if op == '==' or op == '!=':
        ai = type(a) is int
        bi = type(b) is int
        if ai and bi:
            eq = (a == b)
        elif ai or bi:
            raise RErr(line, 'type error')
        else:
            eq = (a is b)
        return 1 if (eq == (op == '==')) else 0
    if type(a) is not int or type(b) is not int:
        raise RErr(line, 'type error')
    if op == '+':
        r = a + b
    elif op == '-':
        r = a - b
    elif op == '*':
        r = a * b
    elif op == '/':
        if b == 0:
            raise RErr(line, 'division by zero')
        r = tdiv(a, b)
    elif op == '%':
        if b == 0:
            raise RErr(line, 'division by zero')
        return a - tdiv(a, b) * b
    elif op == '<':
        return 1 if a < b else 0
    elif op == '<=':
        return 1 if a <= b else 0
    elif op == '>':
        return 1 if a > b else 0
    else:  # '>='
        return 1 if a >= b else 0
    if r > MAXV or r < MINV:
        raise RErr(line, 'overflow')
    return r


def getidx(a, i, line):
    if type(a) is not Arr or type(i) is not int:
        raise RErr(line, 'type error')
    if i < 0 or i >= len(a.items):
        raise RErr(line, 'index out of range')
    return a.items[i]


def call(e, sc):
    line = e[1]
    name = e[2]
    argexprs = e[3]
    f = FUNCS.get(name)
    if f is None:
        raise RErr(line, 'undefined function')
    params, body = f
    if len(argexprs) != len(params):
        raise RErr(line, 'wrong argument count')
    vals = [ev(x, sc) for x in argexprs]
    if DEPTH[0] >= 1000:
        raise RErr(line, 'stack overflow')
    DEPTH[0] += 1
    try:
        d = dict(zip(params, vals))
        try:
            scope = [d]
            for s in body:
                exec_stmt(s, scope)
        except RetSig as r:
            return r.v
        return 0
    finally:
        DEPTH[0] -= 1


def ev(e, sc):
    t = e[0]
    if t == 'var':
        name = e[2]
        for d in reversed(sc):
            if name in d:
                return d[name]
        raise RErr(e[1], 'undefined variable')
    if t == 'int':
        return e[2]
    if t == 'bin':
        a = ev(e[3], sc)
        b = ev(e[4], sc)
        return binop(e[2], a, b, e[1])
    if t == 'index':
        a = ev(e[2], sc)
        i = ev(e[3], sc)
        return getidx(a, i, e[1])
    if t == 'call':
        return call(e, sc)
    if t == 'and':
        a = ev(e[2], sc)
        if type(a) is not int:
            raise RErr(e[1], 'type error')
        if a == 0:
            return 0
        b = ev(e[3], sc)
        if type(b) is not int:
            raise RErr(e[1], 'type error')
        return 1 if b != 0 else 0
    if t == 'or':
        a = ev(e[2], sc)
        if type(a) is not int:
            raise RErr(e[1], 'type error')
        if a != 0:
            return 1
        b = ev(e[3], sc)
        if type(b) is not int:
            raise RErr(e[1], 'type error')
        return 1 if b != 0 else 0
    if t == 'neg':
        a = ev(e[2], sc)
        if type(a) is not int:
            raise RErr(e[1], 'type error')
        r = -a
        if r > MAXV:
            raise RErr(e[1], 'overflow')
        return r
    if t == 'not':
        a = ev(e[2], sc)
        if type(a) is not int:
            raise RErr(e[1], 'type error')
        return 0 if a != 0 else 1
    if t == 'array':
        n = ev(e[2], sc)
        if type(n) is not int:
            raise RErr(e[1], 'type error')
        if n < 0:
            raise RErr(e[1], 'negative size')
        return Arr([0] * n)
    if t == 'len':
        a = ev(e[2], sc)
        if type(a) is not Arr:
            raise RErr(e[1], 'type error')
        return len(a.items)
    if t == 'arrlit':
        return Arr([ev(x, sc) for x in e[2]])
    raise RErr(e[1], 'type error')


def exec_block(stmts, sc):
    sc.append({})
    try:
        for s in stmts:
            exec_stmt(s, sc)
    finally:
        sc.pop()


def assign(s, sc):
    name = s[2]
    idxs = s[3]
    d = None
    for dd in reversed(sc):
        if name in dd:
            d = dd
            break
    if d is None:
        raise RErr(s[1], 'undefined variable')
    if not idxs:
        v = ev(s[4], sc)
        d[name] = v
        return
    cur = d[name]
    for ln, ie in idxs[:-1]:
        iv = ev(ie, sc)
        cur = getidx(cur, iv, ln)
    ln, ie = idxs[-1]
    i = ev(ie, sc)
    v = ev(s[4], sc)
    if type(cur) is not Arr or type(i) is not int:
        raise RErr(ln, 'type error')
    if i < 0 or i >= len(cur.items):
        raise RErr(ln, 'index out of range')
    cur.items[i] = v


def exec_stmt(s, sc):
    t = s[0]
    if t == 'expr':
        ev(s[1], sc)
    elif t == 'print':
        OUT.append(fmt(ev(s[2], sc), set()) + '\n')
    elif t == 'let':
        v = ev(s[3], sc)
        sc[-1][s[2]] = v
    elif t == 'assign':
        assign(s, sc)
    elif t == 'if':
        c = ev(s[2], sc)
        if type(c) is not int:
            raise RErr(s[1], 'type error')
        if c != 0:
            exec_block(s[3], sc)
        elif s[4] is not None:
            exec_block(s[4], sc)
    elif t == 'while':
        while True:
            c = ev(s[2], sc)
            if type(c) is not int:
                raise RErr(s[1], 'type error')
            if c == 0:
                break
            try:
                exec_block(s[3], sc)
            except BreakSig:
                break
            except ContSig:
                pass
    elif t == 'break':
        raise BreakSig()
    elif t == 'continue':
        raise ContSig()
    elif t == 'return':
        v = 0 if s[2] is None else ev(s[2], sc)
        raise RetSig(v)
    elif t == 'block':
        exec_block(s[1], sc)


def solve(src):
    try:
        toks = lex(src)
        p = Parser(toks)
        funcs, stmts = p.program()
    except SynErr as e:
        return "SYNTAX ERROR line %d\n" % e.line
    FUNCS.update(funcs)
    sc = [{}]
    try:
        for s in stmts:
            exec_stmt(s, sc)
    except RErr as e:
        OUT.append("RUNTIME ERROR line %d: %s\n" % (e.line, e.kind))
    return ''.join(OUT)


def main():
    src = sys.stdin.buffer.read().decode('latin-1')
    result = [None]

    def target():
        result[0] = solve(src)

    sys.setrecursionlimit(10 ** 6)
    try:
        threading.stack_size(256 * 1024 * 1024)
    except Exception:
        pass
    th = threading.Thread(target=target)
    th.start()
    th.join()
    if result[0] is not None:
        sys.stdout.write(result[0])
        sys.stdout.flush()


main()
```