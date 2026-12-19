The program works in four steps:

1. **Lexing.** The source is split into tokens, always taking the longest match. Lexing stops at the first invalid token, and an `invalid` token is placed there. The parser never accepts that token, so it fails at the invalid token or earlier.
   - Integer literals are compared by digit count before conversion. This avoids Python 3.12's limit on converting very long digit strings.
2. **Parsing.** A recursive-descent parser fails at the first token it cannot accept, which is the error token the spec asks for. Specific cases:
   - At the end of input, the error line is the line of the last real token.
   - A statement starting with an expression becomes an assignment only if the parsed expression is `IDENT` followed only by indexes. Parentheses are recorded, so `(a) = 1;` fails at the `=`.
   - The static rules are checked at the moment the offending token is read: `break`/`continue` outside a loop, `return` outside a function, duplicate function names, duplicate parameters, and duplicate `let` in the same block.
3. **Compiling.** The syntax tree is turned into Python closures. Each closure carries the line of the token its errors belong to.
4. **Running.**
   - Each function call gets its own list of scope dictionaries.
   - `break`, `continue` and `return` are passed back as return values, not exceptions.
   - A counter limits active calls to 1000.
   - The interpreter runs in a thread with a large stack and a raised recursion limit.
   - Array printing tracks which arrays are on the current printing path, to produce `[...]` for cycles.

```python
import sys, threading

MAX = (1 << 63) - 1
MIN = -(1 << 63)

class RTE(Exception):
    def __init__(s, line, kind):
        s.line = line; s.kind = kind

class SynErr(Exception):
    def __init__(s, line):
        s.line = line

BRK = object(); CNT = object()
KEYWORDS = {'fn','let','if','else','while','break','continue','return','print','array','len'}
TWO = {'==','!=','<=','>=','&&','||'}
ONE = set('+-*/%<>!=()[]{},;')
DIG = set('0123456789')
ALPHA = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_')
ALNUM = ALPHA | DIG

def lex(src):
    toks = []
    i = 0; n = len(src); line = 1
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1; i += 1; continue
        if c == ' ' or c == '\t':
            i += 1; continue
        if c == '#':
            while i < n and src[i] != '\n': i += 1
            continue
        if c in DIG:
            j = i
            while j < n and src[j] in DIG: j += 1
            s2 = src[i:j].lstrip('0')
            if len(s2) > 19 or (s2 and int(s2) > MAX):
                toks.append(('invalid', None, line)); break
            toks.append(('int', int(s2) if s2 else 0, line)); i = j; continue
        if c in ALPHA:
            j = i
            while j < n and src[j] in ALNUM: j += 1
            w = src[i:j]
            toks.append((w if w in KEYWORDS else 'id', w, line)); i = j; continue
        two = src[i:i+2]
        if two in TWO:
            toks.append((two, two, line)); i += 2; continue
        if c in ONE:
            toks.append((c, c, line)); i += 1; continue
        toks.append(('invalid', None, line)); break
    eofline = toks[-1][2] if toks else 1
    toks.append(('eof', None, eofline))
    return toks

class Parser:
    def __init__(self, toks):
        self.t = toks; self.p = 0; self.funcs = {}
    def peek(self): return self.t[self.p][0]
    def expect(self, k):
        tok = self.t[self.p]
        if tok[0] != k: raise SynErr(tok[2])
        self.p += 1
        return tok
    def program(self):
        decl = set(); stmts = []
        while self.peek() != 'eof':
            if self.peek() == 'fn':
                self.funcdef()
            else:
                stmts.append(self.statement(decl, 0, False))
        return stmts
    def funcdef(self):
        self.expect('fn')
        nt = self.expect('id')
        if nt[1] in self.funcs: raise SynErr(nt[2])
        self.funcs[nt[1]] = None
        self.expect('(')
        params = []
        if self.peek() != ')':
            t = self.expect('id'); params.append(t[1])
            while self.peek() == ',':
                self.p += 1
                t = self.expect('id')
                if t[1] in params: raise SynErr(t[2])
                params.append(t[1])
        self.expect(')')
        decl = set(params)
        body = self.block_stmts(decl, 0, True)
        self.funcs[nt[1]] = (params, body)
    def block_stmts(self, decl, loop, infunc):
        self.expect('{')
        stmts = []
        while self.peek() != '}':
            stmts.append(self.statement(decl, loop, infunc))
        self.expect('}')
        return stmts
    def block(self, loop, infunc):
        return ('block', self.block_stmts(set(), loop, infunc))
    def ifstmt(self, loop, infunc):
        tok = self.expect('if')
        self.expect('('); c = self.expr(); self.expect(')')
        th = self.block(loop, infunc)
        el = None
        if self.peek() == 'else':
            self.p += 1
            if self.peek() == 'if':
                el = self.ifstmt(loop, infunc)
            else:
                el = self.block(loop, infunc)
        return ('if', tok[2], c, th, el)
    def statement(self, decl, loop, infunc):
        tok = self.t[self.p]; k = tok[0]
        if k == 'let':
            self.p += 1
            nt = self.expect('id')
            if nt[1] in decl: raise SynErr(nt[2])
            decl.add(nt[1])
            self.expect('=')
            e = self.expr()
            self.expect(';')
            return ('let', nt[1], e)
        if k == 'print':
            self.p += 1
            e = self.expr(); self.expect(';')
            return ('print', e)
        if k == 'if':
            return self.ifstmt(loop, infunc)
        if k == 'while':
            self.p += 1
            self.expect('('); c = self.expr(); self.expect(')')
            b = self.block(loop + 1, infunc)
            return ('while', tok[2], c, b)
        if k == 'break' or k == 'continue':
            if loop == 0: raise SynErr(tok[2])
            self.p += 1
            self.expect(';')
            return (k,)
        if k == 'return':
            if not infunc: raise SynErr(tok[2])
            self.p += 1
            if self.peek() == ';':
                self.p += 1
                return ('return', None)
            e = self.expr(); self.expect(';')
            return ('return', e)
        if k == '{':
            return self.block(loop, infunc)
        e = self.expr()
        if self.peek() == '=':
            eq = self.t[self.p]
            if e[0] == 'var':
                self.p += 1
                v = self.expr(); self.expect(';')
                return ('assign', e[1], e[2], v)
            if e[0] == 'index':
                idxs = []; cur = e
                while cur[0] == 'index':
                    idxs.append((cur[2], cur[3])); cur = cur[1]
                if cur[0] == 'var':
                    idxs.reverse()
                    self.p += 1
                    v = self.expr(); self.expect(';')
                    return ('iassign', cur[1], cur[2], idxs, v)
            raise SynErr(eq[2])
        self.expect(';')
        return ('expr', e)
    def expr(self):
        a = self.andx()
        while self.peek() == '||':
            line = self.t[self.p][2]; self.p += 1
            b = self.andx()
            a = ('or', a, b, line)
        return a
    def andx(self):
        a = self.equality()
        while self.peek() == '&&':
            line = self.t[self.p][2]; self.p += 1
            b = self.equality()
            a = ('and', a, b, line)
        return a
    def equality(self):
        a = self.relation()
        k = self.peek()
        if k == '==' or k == '!=':
            line = self.t[self.p][2]; self.p += 1
            b = self.relation()
            a = ('bin', k, a, b, line)
        return a
    def relation(self):
        a = self.sum()
        k = self.peek()
        if k in ('<', '<=', '>', '>='):
            line = self.t[self.p][2]; self.p += 1
            b = self.sum()
            a = ('bin', k, a, b, line)
        return a
    def sum(self):
        a = self.product()
        while True:
            k = self.peek()
            if k == '+' or k == '-':
                line = self.t[self.p][2]; self.p += 1
                b = self.product()
                a = ('bin', k, a, b, line)
            else:
                return a
    def product(self):
        a = self.unary()
        while True:
            k = self.peek()
            if k == '*' or k == '/' or k == '%':
                line = self.t[self.p][2]; self.p += 1
                b = self.unary()
                a = ('bin', k, a, b, line)
            else:
                return a
    def unary(self):
        k = self.peek()
        if k == '-' or k == '!':
            line = self.t[self.p][2]; self.p += 1
            e = self.unary()
            return ('neg' if k == '-' else 'not', e, line)
        return self.postfix()
    def postfix(self):
        e = self.primary()
        while self.peek() == '[':
            line = self.t[self.p][2]; self.p += 1
            i = self.expr()
            self.expect(']')
            e = ('index', e, i, line)
        return e
    def args(self, close):
        if self.peek() == close:
            self.p += 1
            return []
        a = [self.expr()]
        while self.peek() == ',':
            self.p += 1
            a.append(self.expr())
        self.expect(close)
        return a
    def primary(self):
        tok = self.t[self.p]; k = tok[0]
        if k == 'int':
            self.p += 1
            return ('int', tok[1])
        if k == 'id':
            self.p += 1
            if self.peek() == '(':
                self.p += 1
                a = self.args(')')
                return ('call', tok[1], a, tok[2])
            return ('var', tok[1], tok[2])
        if k == 'array' or k == 'len':
            self.p += 1
            self.expect('(')
            e = self.expr()
            self.expect(')')
            return (k, e, tok[2])
        if k == '(':
            self.p += 1
            e = self.expr()
            self.expect(')')
            return ('paren', e)
        if k == '[':
            self.p += 1
            a = self.args(']')
            return ('list', a)
        raise SynErr(tok[2])

def fmt(v, stack):
    if type(v) is int: return str(v)
    i = id(v)
    if i in stack: return '[...]'
    stack.add(i)
    s = '[' + ', '.join([fmt(x, stack) for x in v]) + ']'
    stack.discard(i)
    return s

def build(funcs_ast, top, out):
    cfuncs = {}
    depth = [0]

    def mk_bin(op, fa, fb, line):
        if op == '+':
            def f(env):
                x = fa(env); y = fb(env)
                if type(x) is not int or type(y) is not int: raise RTE(line, 'type error')
                r = x + y
                if r > MAX or r < MIN: raise RTE(line, 'overflow')
                return r
        elif op == '-':
            def f(env):
                x = fa(env); y = fb(env)
                if type(x) is not int or type(y) is not int: raise RTE(line, 'type error')
                r = x - y
                if r > MAX or r < MIN: raise RTE(line, 'overflow')
                return r
        elif op == '*':
            def f(env):
                x = fa(env); y = fb(env)
                if type(x) is not int or type(y) is not int: raise RTE(line, 'type error')
                r = x * y
                if r > MAX or r < MIN: raise RTE(line, 'overflow')
                return r
        elif op == '/':
            def f(env):
                x = fa(env); y = fb(env)
                if type(x) is not int or type(y) is not int: raise RTE(line, 'type error')
                if y == 0: raise RTE(line, 'division by zero')
                q = abs(x) // abs(y)
                if (x < 0) != (y < 0): q = -q
                if q > MAX: raise RTE(line, 'overflow')
                return q
        elif op == '%':
            def f(env):
                x = fa(env); y = fb(env)
                if type(x) is not int or type(y) is not int: raise RTE(line, 'type error')
                if y == 0: raise RTE(line, 'division by zero')
                q = abs(x) // abs(y)
                if (x < 0) != (y < 0): q = -q
                return x - q * y
        elif op == '==' or op == '!=':
            eq = op == '=='
            def f(env):
                x = fa(env); y = fb(env)
                tx = type(x); ty = type(y)
                if tx is int and ty is int:
                    r = x == y
                elif tx is list and ty is list:
                    r = x is y
                else:
                    raise RTE(line, 'type error')
                return 1 if r == eq else 0
        else:
            if op == '<': cmp = lambda x, y: x < y
            elif op == '<=': cmp = lambda x, y: x <= y
            elif op == '>': cmp = lambda x, y: x > y
            else: cmp = lambda x, y: x >= y
            def f(env):
                x = fa(env); y = fb(env)
                if type(x) is not int or type(y) is not int: raise RTE(line, 'type error')
                return 1 if cmp(x, y) else 0
        return f

    def cx(node):
        k = node[0]
        if k == 'int':
            v = node[1]
            return lambda env: v
        if k == 'paren':
            return cx(node[1])
        if k == 'var':
            name = node[1]; line = node[2]
            def f(env):
                d = env[-1]
                if name in d: return d[name]
                for d in reversed(env):
                    if name in d: return d[name]
                raise RTE(line, 'undefined variable')
            return f
        if k == 'list':
            fs = [cx(a) for a in node[1]]
            return lambda env: [g(env) for g in fs]
        if k == 'array':
            fe = cx(node[1]); line = node[2]
            def f(env):
                v = fe(env)
                if type(v) is not int: raise RTE(line, 'type error')
                if v < 0: raise RTE(line, 'negative size')
                return [0] * v
            return f
        if k == 'len':
            fe = cx(node[1]); line = node[2]
            def f(env):
                v = fe(env)
                if type(v) is not list: raise RTE(line, 'type error')
                return len(v)
            return f
        if k == 'index':
            fa = cx(node[1]); fi = cx(node[2]); line = node[3]
            def f(env):
                a = fa(env); i = fi(env)
                if type(a) is not list or type(i) is not int: raise RTE(line, 'type error')
                if i < 0 or i >= len(a): raise RTE(line, 'index out of range')
                return a[i]
            return f
        if k == 'neg':
            fe = cx(node[1]); line = node[2]
            def f(env):
                v = fe(env)
                if type(v) is not int: raise RTE(line, 'type error')
                if v == MIN: raise RTE(line, 'overflow')
                return -v
            return f
        if k == 'not':
            fe = cx(node[1]); line = node[2]
            def f(env):
                v = fe(env)
                if type(v) is not int: raise RTE(line, 'type error')
                return 1 if v == 0 else 0
            return f
        if k == 'and':
            fa = cx(node[1]); fb = cx(node[2]); line = node[3]
            def f(env):
                a = fa(env)
                if type(a) is not int: raise RTE(line, 'type error')
                if a == 0: return 0
                b = fb(env)
                if type(b) is not int: raise RTE(line, 'type error')
                return 1 if b != 0 else 0
            return f
        if k == 'or':
            fa = cx(node[1]); fb = cx(node[2]); line = node[3]
            def f(env):
                a = fa(env)
                if type(a) is not int: raise RTE(line, 'type error')
                if a != 0: return 1
                b = fb(env)
                if type(b) is not int: raise RTE(line, 'type error')
                return 1 if b != 0 else 0
            return f
        if k == 'bin':
            return mk_bin(node[1], cx(node[2]), cx(node[3]), node[4])
        if k == 'call':
            name = node[1]; fs = [cx(a) for a in node[2]]; line = node[3]; n = len(fs)
            def f(env):
                fd = cfuncs.get(name)
                if fd is None: raise RTE(line, 'undefined function')
                params, body = fd
                if len(params) != n: raise RTE(line, 'wrong argument count')
                vals = [g(env) for g in fs]
                if depth[0] >= 1000: raise RTE(line, 'stack overflow')
                depth[0] += 1
                r = body([dict(zip(params, vals))])
                depth[0] -= 1
                if r is None: return 0
                return r[0]
            return f
        raise Exception('bad node')

    def seq(stmts):
        fs = [cs(s) for s in stmts]
        def f(env):
            for s in fs:
                r = s(env)
                if r is not None: return r
            return None
        return f

    def cs(st):
        k = st[0]
        if k == 'let':
            name = st[1]; fe = cx(st[2])
            def f(env):
                v = fe(env)
                env[-1][name] = v
            return f
        if k == 'assign':
            name = st[1]; line = st[2]; fe = cx(st[3])
            def f(env):
                for d in reversed(env):
                    if name in d: break
                else:
                    raise RTE(line, 'undefined variable')
                v = fe(env)
                d[name] = v
            return f
        if k == 'iassign':
            name = st[1]; line = st[2]
            idxs = [(cx(e), ln) for e, ln in st[3]]
            pre = idxs[:-1]; flast, lastline = idxs[-1]
            fe = cx(st[4])
            def f(env):
                for d in reversed(env):
                    if name in d:
                        cur = d[name]; break
                else:
                    raise RTE(line, 'undefined variable')
                for fi, ln in pre:
                    i = fi(env)
                    if type(cur) is not list or type(i) is not int: raise RTE(ln, 'type error')
                    if i < 0 or i >= len(cur): raise RTE(ln, 'index out of range')
                    cur = cur[i]
                i = flast(env)
                v = fe(env)
                if type(cur) is not list or type(i) is not int: raise RTE(lastline, 'type error')
                if i < 0 or i >= len(cur): raise RTE(lastline, 'index out of range')
                cur[i] = v
            return f
        if k == 'expr':
            fe = cx(st[1])
            def f(env):
                fe(env)
            return f
        if k == 'print':
            fe = cx(st[1])
            def f(env):
                out.append(fmt(fe(env), set()))
            return f
        if k == 'if':
            line = st[1]; fc = cx(st[2]); ft = cs(st[3])
            fel = cs(st[4]) if st[4] is not None else None
            def f(env):
                c = fc(env)
                if type(c) is not int: raise RTE(line, 'type error')
                if c != 0:
                    return ft(env)
                elif fel is not None:
                    return fel(env)
                return None
            return f
        if k == 'while':
            line = st[1]; fc = cx(st[2]); fb = cs(st[3])
            def f(env):
                while True:
                    c = fc(env)
                    if type(c) is not int: raise RTE(line, 'type error')
                    if c == 0: break
                    r = fb(env)
                    if r is not None:
                        if r is BRK: break
                        if r is CNT: continue
                        return r
                return None
            return f
        if k == 'break':
            return lambda env: BRK
        if k == 'continue':
            return lambda env: CNT
        if k == 'return':
            if st[1] is None:
                return lambda env: (0,)
            fe = cx(st[1])
            return lambda env: (fe(env),)
        if k == 'block':
            fs = [cs(s) for s in st[1]]
            def f(env):
                env.append({})
                for s in fs:
                    r = s(env)
                    if r is not None:
                        env.pop()
                        return r
                env.pop()
                return None
            return f
        raise Exception('bad stmt')

    for name, (params, body) in funcs_ast.items():
        cfuncs[name] = (params, seq(body))
    return seq(top)

def main():
    src = sys.stdin.read()
    toks = lex(src)
    p = Parser(toks)
    try:
        top = p.program()
    except SynErr as e:
        sys.stdout.write("SYNTAX ERROR line %d\n" % e.line)
        return
    out = []
    run = build(p.funcs, top, out)
    try:
        run([{}])
    except RTE as e:
        out.append("RUNTIME ERROR line %d: %s" % (e.line, e.kind))
    if out:
        sys.stdout.write('\n'.join(out) + '\n')

sys.setrecursionlimit(1000000)
try:
    threading.stack_size(512 * 1024 * 1024)
except Exception:
    try:
        threading.stack_size(128 * 1024 * 1024)
    except Exception:
        pass
t = threading.Thread(target=main)
t.start()
t.join()
```