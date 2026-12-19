```python
import sys
import threading

MAXI = 9223372036854775807
MINI = -9223372036854775808

KEYWORDS = {'fn', 'let', 'if', 'else', 'while', 'break', 'continue',
            'return', 'print', 'array', 'len'}

OUT = []
FUNCS = {}
DEPTH = [0]
BRK = ('brk',)
CNT = ('cnt',)


class SynErr(Exception):
    def __init__(self, line):
        self.line = line


class RtErr(Exception):
    def __init__(self, line, kind):
        self.line = line
        self.kind = kind


class Arr:
    __slots__ = ('items',)

    def __init__(self, items):
        self.items = items


class Env:
    __slots__ = ('vars', 'parent')

    def __init__(self, parent, vars=None):
        self.parent = parent
        self.vars = {} if vars is None else vars


def lex(src):
    toks = []
    i = 0
    n = len(src)
    line = 1
    ops1 = set('+-*/%<>=!()[]{},;')
    ops2 = ('==', '!=', '<=', '>=', '&&', '||')
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1
            i += 1
            continue
        if c in ' \t\r':
            i += 1
            continue
        if c == '#':
            while i < n and src[i] != '\n':
                i += 1
            continue
        if '0' <= c <= '9':
            j = i
            while j < n and '0' <= src[j] <= '9':
                j += 1
            s = src[i:j].lstrip('0') or '0'
            if len(s) > 19 or int(s) > MAXI:
                toks.append(('INVALID', None, line))
                break
            toks.append(('INT', int(s), line))
            i = j
            continue
        if ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_':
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
                toks.append(('ID', w, line))
            i = j
            continue
        two = src[i:i + 2]
        if two in ops2:
            toks.append((two, two, line))
            i += 2
            continue
        if c in ops1:
            toks.append((c, c, line))
            i += 1
            continue
        toks.append(('INVALID', None, line))
        break
    last = toks[-1][2] if toks else 1
    toks.append(('EOF', None, last))
    return toks


class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.p = 0
        self.funcs = {}
        self.fnames = set()
        self.scopes = [set()]
        self.loop = 0
        self.infunc = False

    def peek(self):
        return self.toks[self.p]

    def kind(self):
        return self.toks[self.p][0]

    def adv(self):
        t = self.toks[self.p]
        self.p += 1
        return t

    def expect(self, k):
        t = self.toks[self.p]
        if t[0] != k:
            raise SynErr(t[2])
        self.p += 1
        return t

    def fail(self, t):
        raise SynErr(t[2])

    def program(self):
        stmts = []
        while self.kind() != 'EOF':
            if self.kind() == 'fn':
                self.funcdef()
            else:
                stmts.append(self.stmt())
        return stmts

    def funcdef(self):
        self.adv()
        nt = self.expect('ID')
        if nt[1] in self.fnames:
            self.fail(nt)
        self.fnames.add(nt[1])
        self.expect('(')
        params = []
        pset = set()
        if self.kind() == 'ID':
            pt = self.adv()
            params.append(pt[1])
            pset.add(pt[1])
            while self.kind() == ',':
                self.adv()
                pt = self.expect('ID')
                if pt[1] in pset:
                    self.fail(pt)
                pset.add(pt[1])
                params.append(pt[1])
        self.expect(')')
        saved = (self.loop, self.infunc, self.scopes)
        self.loop = 0
        self.infunc = True
        self.scopes = []
        body = self.block(pset)
        self.loop, self.infunc, self.scopes = saved
        self.funcs[nt[1]] = (params, body)

    def block(self, init=None):
        self.expect('{')
        self.scopes.append(init if init is not None else set())
        stmts = []
        while self.kind() != '}':
            stmts.append(self.stmt())
        self.adv()
        self.scopes.pop()
        return stmts

    def target(self, e):
        idx = []
        node = e
        while node[0] == 'index':
            idx.append((node[1], node[3]))
            node = node[2]
        if node[0] != 'var':
            return None
        idx.reverse()
        return (node[1], node[2], idx)

    def stmt(self):
        t = self.peek()
        k = t[0]
        if k == 'let':
            self.adv()
            nt = self.expect('ID')
            if nt[1] in self.scopes[-1]:
                self.fail(nt)
            self.scopes[-1].add(nt[1])
            self.expect('=')
            e = self.expr()
            self.expect(';')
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
            if self.loop == 0:
                self.fail(t)
            self.adv()
            self.expect(';')
            return (k, t[2])
        if k == 'return':
            if not self.infunc:
                self.fail(t)
            self.adv()
            if self.kind() == ';':
                self.adv()
                return ('return', t[2], None)
            e = self.expr()
            self.expect(';')
            return ('return', t[2], e)
        if k == '{':
            return ('block', self.block())
        e = self.expr()
        if self.kind() == '=':
            eq = self.peek()
            tgt = self.target(e)
            if tgt is None:
                self.fail(eq)
            self.adv()
            rhs = self.expr()
            self.expect(';')
            return ('assign', tgt[0], tgt[1], tgt[2], rhs)
        self.expect(';')
        return ('expr', e)

    def ifstmt(self):
        t = self.adv()
        self.expect('(')
        c = self.expr()
        self.expect(')')
        then = self.block()
        els = None
        if self.kind() == 'else':
            self.adv()
            if self.kind() == 'if':
                els = [self.ifstmt()]
            else:
                els = self.block()
        return ('if', t[2], c, then, els)

    def expr(self):
        left = self.andexpr()
        while self.kind() == '||':
            t = self.adv()
            right = self.andexpr()
            left = ('or', t[2], left, right)
        return left

    def andexpr(self):
        left = self.equality()
        while self.kind() == '&&':
            t = self.adv()
            right = self.equality()
            left = ('and', t[2], left, right)
        return left

    def equality(self):
        left = self.relation()
        if self.kind() in ('==', '!='):
            t = self.adv()
            right = self.relation()
            left = ('bin', t[2], t[0], left, right)
        return left

    def relation(self):
        left = self.sum()
        if self.kind() in ('<', '<=', '>', '>='):
            t = self.adv()
            right = self.sum()
            left = ('bin', t[2], t[0], left, right)
        return left

    def sum(self):
        left = self.product()
        while self.kind() in ('+', '-'):
            t = self.adv()
            right = self.product()
            left = ('bin', t[2], t[0], left, right)
        return left

    def product(self):
        left = self.unary()
        while self.kind() in ('*', '/', '%'):
            t = self.adv()
            right = self.unary()
            left = ('bin', t[2], t[0], left, right)
        return left

    def unary(self):
        k = self.kind()
        if k in ('-', '!'):
            t = self.adv()
            e = self.unary()
            return ('neg' if k == '-' else 'not', t[2], e)
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while self.kind() == '[':
            t = self.adv()
            i = self.expr()
            self.expect(']')
            e = ('index', t[2], e, i)
        return e

    def primary(self):
        t = self.peek()
        k = t[0]
        if k == 'INT':
            self.adv()
            return ('int', t[2], t[1])
        if k == 'ID':
            self.adv()
            if self.kind() == '(':
                self.adv()
                args = self.args()
                self.expect(')')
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
            return ('paren', t[2], e)
        if k == '[':
            self.adv()
            args = self.args()
            self.expect(']')
            return ('arr', t[2], args)
        self.fail(t)

    def args(self):
        if self.kind() in (')', ']'):
            return []
        lst = [self.expr()]
        while self.kind() == ',':
            self.adv()
            lst.append(self.expr())
        return lst


def find(env, name):
    while env is not None:
        if name in env.vars:
            return env
        env = env.parent
    return None


def getidx(b, i, line):
    if type(b) is not Arr or type(i) is not int:
        raise RtErr(line, 'type error')
    if i < 0 or i >= len(b.items):
        raise RtErr(line, 'index out of range')
    return b.items[i]


def binop(op, a, b, line):
    if op == '==' or op == '!=':
        ta = type(a)
        tb = type(b)
        if ta is int and tb is int:
            eq = (a == b)
        elif ta is Arr and tb is Arr:
            eq = (a is b)
        else:
            raise RtErr(line, 'type error')
        if op == '==':
            return 1 if eq else 0
        return 0 if eq else 1
    if type(a) is not int or type(b) is not int:
        raise RtErr(line, 'type error')
    if op == '+':
        r = a + b
    elif op == '-':
        r = a - b
    elif op == '*':
        r = a * b
    elif op == '/' or op == '%':
        if b == 0:
            raise RtErr(line, 'division by zero')
        q = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            q = -q
        if op == '/':
            r = q
        else:
            return a - q * b
    elif op == '<':
        return 1 if a < b else 0
    elif op == '<=':
        return 1 if a <= b else 0
    elif op == '>':
        return 1 if a > b else 0
    elif op == '>=':
        return 1 if a >= b else 0
    else:
        raise RtErr(line, 'type error')
    if r < MINI or r > MAXI:
        raise RtErr(line, 'overflow')
    return r


def docall(n, env):
    name = n[2]
    line = n[1]
    f = FUNCS.get(name)
    if f is None:
        raise RtErr(line, 'undefined function')
    params, body = f
    if len(n[3]) != len(params):
        raise RtErr(line, 'wrong argument count')
    args = [ev(x, env) for x in n[3]]
    if DEPTH[0] >= 1000:
        raise RtErr(line, 'stack overflow')
    DEPTH[0] += 1
    fenv = Env(None, dict(zip(params, args)))
    r = exec_stmts(body, fenv)
    DEPTH[0] -= 1
    if r is not None and r[0] == 'ret':
        return r[1]
    return 0


def ev(n, env):
    k = n[0]
    if k == 'int':
        return n[2]
    if k == 'var':
        name = n[2]
        e = env
        while e is not None:
            d = e.vars
            if name in d:
                return d[name]
            e = e.parent
        raise RtErr(n[1], 'undefined variable')
    if k == 'bin':
        a = ev(n[3], env)
        b = ev(n[4], env)
        return binop(n[2], a, b, n[1])
    if k == 'and':
        a = ev(n[2], env)
        if type(a) is not int:
            raise RtErr(n[1], 'type error')
        if a == 0:
            return 0
        b = ev(n[3], env)
        if type(b) is not int:
            raise RtErr(n[1], 'type error')
        return 1 if b != 0 else 0
    if k == 'or':
        a = ev(n[2], env)
        if type(a) is not int:
            raise RtErr(n[1], 'type error')
        if a != 0:
            return 1
        b = ev(n[3], env)
        if type(b) is not int:
            raise RtErr(n[1], 'type error')
        return 1 if b != 0 else 0
    if k == 'neg':
        a = ev(n[2], env)
        if type(a) is not int:
            raise RtErr(n[1], 'type error')
        r = -a
        if r > MAXI:
            raise RtErr(n[1], 'overflow')
        return r
    if k == 'not':
        a = ev(n[2], env)
        if type(a) is not int:
            raise RtErr(n[1], 'type error')
        return 1 if a == 0 else 0
    if k == 'index':
        b = ev(n[2], env)
        i = ev(n[3], env)
        return getidx(b, i, n[1])
    if k == 'call':
        return docall(n, env)
    if k == 'arr':
        return Arr([ev(x, env) for x in n[2]])
    if k == 'array':
        a = ev(n[2], env)
        if type(a) is not int:
            raise RtErr(n[1], 'type error')
        if a < 0:
            raise RtErr(n[1], 'negative size')
        return Arr([0] * a)
    if k == 'len':
        a = ev(n[2], env)
        if type(a) is not Arr:
            raise RtErr(n[1], 'type error')
        return len(a.items)
    if k == 'paren':
        return ev(n[2], env)
    raise RtErr(n[1], 'type error')


def exec_stmts(stmts, env):
    for s in stmts:
        r = exec_stmt(s, env)
        if r is not None:
            return r
    return None


def exec_stmt(s, env):
    k = s[0]
    if k == 'expr':
        ev(s[1], env)
        return None
    if k == 'let':
        v = ev(s[3], env)
        env.vars[s[2]] = v
        return None
    if k == 'print':
        v = ev(s[2], env)
        OUT.append(fmt(v, set()) + '\n')
        return None
    if k == 'assign':
        nline, name, idx, rhs = s[1], s[2], s[3], s[4]
        e = find(env, name)
        if e is None:
            raise RtErr(nline, 'undefined variable')
        if not idx:
            v = ev(rhs, env)
            e.vars[name] = v
            return None
        cur = e.vars[name]
        for bl, ie in idx[:-1]:
            i = ev(ie, env)
            cur = getidx(cur, i, bl)
        bl, ie = idx[-1]
        i = ev(ie, env)
        v = ev(rhs, env)
        if type(cur) is not Arr:
            raise RtErr(bl, 'type error')
        if type(i) is not int:
            raise RtErr(bl, 'type error')
        if i < 0 or i >= len(cur.items):
            raise RtErr(bl, 'index out of range')
        cur.items[i] = v
        return None
    if k == 'if':
        c = ev(s[2], env)
        if type(c) is not int:
            raise RtErr(s[1], 'type error')
        if c != 0:
            return exec_stmts(s[3], Env(env))
        if s[4] is not None:
            return exec_stmts(s[4], Env(env))
        return None
    if k == 'while':
        cond = s[2]
        body = s[3]
        while True:
            c = ev(cond, env)
            if type(c) is not int:
                raise RtErr(s[1], 'type error')
            if c == 0:
                break
            r = exec_stmts(body, Env(env))
            if r is not None:
                if r is BRK:
                    break
                if r is CNT:
                    continue
                return r
        return None
    if k == 'block':
        return exec_stmts(s[1], Env(env))
    if k == 'break':
        return BRK
    if k == 'continue':
        return CNT
    if k == 'return':
        if s[2] is None:
            return ('ret', 0)
        return ('ret', ev(s[2], env))
    return None


def fmt(v, act):
    if type(v) is int:
        return str(v)
    if id(v) in act:
        return '[...]'
    act.add(id(v))
    s = '[' + ', '.join([fmt(x, act) for x in v.items]) + ']'
    act.discard(id(v))
    return s


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    toks = lex(data)
    p = Parser(toks)
    try:
        top = p.program()
    except SynErr as e:
        sys.stdout.write("SYNTAX ERROR line %d\n" % e.line)
        return
    global FUNCS
    FUNCS = p.funcs
    top_env = Env(None)
    try:
        exec_stmts(top, top_env)
    except RtErr as e:
        OUT.append("RUNTIME ERROR line %d: %s\n" % (e.line, e.kind))
    sys.stdout.write(''.join(OUT))


if __name__ == '__main__':
    sys.setrecursionlimit(1000000)
    try:
        threading.stack_size(256 * 1024 * 1024)
    except Exception:
        pass
    t = threading.Thread(target=main)
    t.start()
    t.join()
```