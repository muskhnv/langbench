The program checks the whole input first: a lexer, then a recursive-descent parser that also enforces the static rules. If the program is valid, it runs by compiling the syntax tree into Python closures and walking them.

**Syntax errors**
- The grammar can be decided one token ahead, so the token where parsing fails is the first token no valid program could contain.
- The lexer stops at the first invalid token. The parser always fails at that token or earlier.
- The static rules are checked while parsing, so their error token is found at the right point. These are: `break`/`continue` outside a loop, `return` outside a function, and duplicate function, parameter or `let` names.
- Running out of tokens reports the line of the last real token.
- A statement that starts with an identifier is first parsed as an expression. If `=` follows, the same tokens are parsed again as a target (`IDENT {[expr]}`). If that parse does not end exactly at the `=`, the error is reported at the `=`.
- Integer literals longer than 19 significant digits are rejected before calling `int()`. This avoids Python's 4300-digit limit on converting strings to integers.

**Running**
- Each function call gets its own list of scope dictionaries, so a function never sees top-level or caller variables.
- `break`, `continue` and `return` are passed back as return signals from statement closures. Runtime errors are exceptions that carry the line and kind.
- Every operation checks types first, then division by zero, then overflow, in the order the spec requires.
- A call counter enforces the 1000-call limit.
- The interpreter runs in a thread with a large stack, so deep recursion is safe.

```python
import sys, threading

MAXI = (1 << 63) - 1
MINI = -(1 << 63)
KW = {'fn','let','if','else','while','break','continue','return','print','array','len'}
TWO = {'==','!=','<=','>=','&&','||'}
ONE = set('+-*/%<>!=()[]{},;')

class SynErr(Exception):
    def __init__(s, line): s.line = line
class RErr(Exception):
    def __init__(s, line, kind): s.line = line; s.kind = kind

OUT = []
DEPTH = [0]
BRK = object()
CNT = object()

def isal(c): return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'
def isdg(c): return '0' <= c <= '9'

def lex(src):
    toks = []; i = 0; n = len(src); line = 1
    while i < n:
        c = src[i]
        if c == '\n': line += 1; i += 1
        elif c == ' ' or c == '\t': i += 1
        elif c == '#':
            j = src.find('\n', i)
            if j < 0: j = n
            i = j
        elif isdg(c):
            j = i
            while j < n and isdg(src[j]): j += 1
            s = src[i:j].lstrip('0')
            if len(s) > 19 or (s and int(s) > MAXI):
                toks.append(('INV', None, line)); return toks
            toks.append(('INT', int(s) if s else 0, line)); i = j
        elif isal(c):
            j = i + 1
            while j < n and (isal(src[j]) or isdg(src[j])): j += 1
            w = src[i:j]
            toks.append((w, None, line) if w in KW else ('ID', w, line)); i = j
        elif src[i:i+2] in TWO:
            toks.append((src[i:i+2], None, line)); i += 2
        elif c in ONE:
            toks.append((c, None, line)); i += 1
        else:
            toks.append(('INV', None, line)); return toks
    return toks

def te(line): raise RErr(line, 'type error')

def mk_const(v):
    return lambda env: v

def lookup_dict(env, name, line):
    i = len(env) - 1
    while i >= 0:
        d = env[i]
        if name in d: return d
        i -= 1
    raise RErr(line, 'undefined variable')

def mk_var(name, line):
    def f(env):
        i = len(env) - 1
        while i >= 0:
            d = env[i]
            if name in d: return d[name]
            i -= 1
        raise RErr(line, 'undefined variable')
    return f

def mk_arith(op, a, b, line):
    if op == '+':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            r = x + y
            if r > MAXI or r < MINI: raise RErr(line, 'overflow')
            return r
    elif op == '-':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            r = x - y
            if r > MAXI or r < MINI: raise RErr(line, 'overflow')
            return r
    elif op == '*':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            r = x * y
            if r > MAXI or r < MINI: raise RErr(line, 'overflow')
            return r
    elif op == '/':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            if y == 0: raise RErr(line, 'division by zero')
            q = abs(x) // abs(y)
            if (x < 0) != (y < 0): q = -q
            if q > MAXI: raise RErr(line, 'overflow')
            return q
    else:
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            if y == 0: raise RErr(line, 'division by zero')
            q = abs(x) // abs(y)
            if (x < 0) != (y < 0): q = -q
            return x - q * y
    return f

def mk_rel(op, a, b, line):
    if op == '<':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            return 1 if x < y else 0
    elif op == '<=':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            return 1 if x <= y else 0
    elif op == '>':
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            return 1 if x > y else 0
    else:
        def f(env):
            x = a(env); y = b(env)
            if type(x) is not int or type(y) is not int: te(line)
            return 1 if x >= y else 0
    return f

def mk_eq(neg, a, b, line):
    def f(env):
        x = a(env); y = b(env)
        tx = type(x) is int; ty = type(y) is int
        if tx != ty: te(line)
        if tx: r = (x == y)
        else: r = (x is y)
        if neg: r = not r
        return 1 if r else 0
    return f

def mk_and(a, b, line):
    def f(env):
        x = a(env)
        if type(x) is not int: te(line)
        if x == 0: return 0
        y = b(env)
        if type(y) is not int: te(line)
        return 1 if y != 0 else 0
    return f

def mk_or(a, b, line):
    def f(env):
        x = a(env)
        if type(x) is not int: te(line)
        if x != 0: return 1
        y = b(env)
        if type(y) is not int: te(line)
        return 1 if y != 0 else 0
    return f

def mk_neg(a, line):
    def f(env):
        x = a(env)
        if type(x) is not int: te(line)
        if x == MINI: raise RErr(line, 'overflow')
        return -x
    return f

def mk_not(a, line):
    def f(env):
        x = a(env)
        if type(x) is not int: te(line)
        return 1 if x == 0 else 0
    return f

def mk_idx(a, b, line):
    def f(env):
        x = a(env); i = b(env)
        if type(x) is not list or type(i) is not int: te(line)
        if i < 0 or i >= len(x): raise RErr(line, 'index out of range')
        return x[i]
    return f

def mk_arr(elems):
    def f(env):
        return [e(env) for e in elems]
    return f

def mk_array(e, line):
    def f(env):
        v = e(env)
        if type(v) is not int: te(line)
        if v < 0: raise RErr(line, 'negative size')
        return [0] * v
    return f

def mk_len(e, line):
    def f(env):
        v = e(env)
        if type(v) is not list: te(line)
        return len(v)
    return f

def mk_call(funcs, name, args, line):
    n = len(args)
    def f(env):
        fd = funcs.get(name)
        if fd is None: raise RErr(line, 'undefined function')
        params, body = fd
        if len(params) != n: raise RErr(line, 'wrong argument count')
        vals = [a(env) for a in args]
        if DEPTH[0] >= 1000: raise RErr(line, 'stack overflow')
        DEPTH[0] += 1
        r = body([dict(zip(params, vals))])
        DEPTH[0] -= 1
        if r is None: return 0
        return r[0]
    return f

def fmt(v, active, parts):
    if type(v) is int:
        parts.append(str(v)); return
    if id(v) in active:
        parts.append('[...]'); return
    active.add(id(v))
    parts.append('[')
    first = True
    for e in v:
        if not first: parts.append(', ')
        first = False
        if type(e) is int: parts.append(str(e))
        else: fmt(e, active, parts)
    parts.append(']')
    active.discard(id(v))

def mk_print(e):
    def f(env):
        v = e(env)
        if type(v) is int: OUT.append(str(v))
        else:
            parts = []
            fmt(v, set(), parts)
            OUT.append(''.join(parts))
    return f

def mk_exprstmt(e):
    def f(env):
        e(env)
    return f

def mk_let(name, e):
    def f(env):
        v = e(env)
        env[-1][name] = v
    return f

def mk_assign(name, nline, e):
    def f(env):
        d = lookup_dict(env, name, nline)
        d[name] = e(env)
    return f

def mk_iassign(name, nline, mids, last, lline, e):
    def f(env):
        d = lookup_dict(env, name, nline)
        cur = d[name]
        for idx, ln in mids:
            i = idx(env)
            if type(cur) is not list or type(i) is not int: te(ln)
            if i < 0 or i >= len(cur): raise RErr(ln, 'index out of range')
            cur = cur[i]
        i = last(env); v = e(env)
        if type(cur) is not list or type(i) is not int: te(lline)
        if i < 0 or i >= len(cur): raise RErr(lline, 'index out of range')
        cur[i] = v
    return f

def mk_seq(stmts):
    def f(env):
        for st in stmts:
            r = st(env)
            if r is not None: return r
        return None
    return f

def mk_block(stmts):
    def f(env):
        env.append({})
        for st in stmts:
            r = st(env)
            if r is not None:
                env.pop(); return r
        env.pop()
        return None
    return f

def mk_if(c, a, b, line):
    def f(env):
        v = c(env)
        if type(v) is not int: te(line)
        if v != 0: return a(env)
        if b is not None: return b(env)
        return None
    return f

def mk_while(c, body, line):
    def f(env):
        while True:
            v = c(env)
            if type(v) is not int: te(line)
            if v == 0: return None
            r = body(env)
            if r is not None:
                if r is BRK: return None
                if r is CNT: continue
                return r
    return f

def mk_return(e):
    if e is None:
        return lambda env: (0,)
    def f(env):
        return (e(env),)
    return f

EXPR_START = {'INT','ID','-','!','(','[','array','len'}

class Parser:
    def __init__(s, toks):
        s.t = toks; s.p = 0; s.funcs = {}; s.infunc = False; s.loop = 0
    def peek(s): return s.t[s.p][0]
    def adv(s):
        tok = s.t[s.p]; s.p += 1; return tok
    def err(s): raise SynErr(s.t[s.p][2])
    def expect(s, k):
        if s.t[s.p][0] != k: s.err()
        return s.adv()

    def program(s):
        top = set(); stmts = []
        while s.peek() != 'EOF':
            if s.peek() == 'fn': s.funcdef()
            else: stmts.append(s.stmt(top))
        return mk_seq(stmts)

    def funcdef(s):
        s.adv()
        nt = s.expect('ID')
        if nt[1] in s.funcs: raise SynErr(nt[2])
        s.funcs[nt[1]] = None
        s.expect('(')
        params = []
        if s.peek() != ')':
            t = s.expect('ID'); params.append(t[1])
            while s.peek() == ',':
                s.adv()
                t = s.expect('ID')
                if t[1] in params: raise SynErr(t[2])
                params.append(t[1])
        s.expect(')')
        s.infunc = True; s.loop = 0
        body = s.block_stmts(set(params))
        s.infunc = False
        s.funcs[nt[1]] = (params, mk_seq(body))

    def block_stmts(s, declared):
        s.expect('{')
        lst = []
        while s.peek() != '}':
            lst.append(s.stmt(declared))
        s.adv()
        return lst

    def block(s):
        return mk_block(s.block_stmts(set()))

    def ifstmt(s):
        t = s.adv()
        s.expect('('); c = s.expr(); s.expect(')')
        a = s.block(); b = None
        if s.peek() == 'else':
            s.adv()
            if s.peek() == 'if': b = s.ifstmt()
            else: b = s.block()
        return mk_if(c, a, b, t[2])

    def stmt(s, declared):
        k = s.peek()
        if k == 'let':
            s.adv()
            nt = s.expect('ID')
            if nt[1] in declared: raise SynErr(nt[2])
            declared.add(nt[1])
            s.expect('=')
            e = s.expr(); s.expect(';')
            return mk_let(nt[1], e)
        if k == 'print':
            s.adv(); e = s.expr(); s.expect(';')
            return mk_print(e)
        if k == 'if':
            return s.ifstmt()
        if k == 'while':
            t = s.adv()
            s.expect('('); c = s.expr(); s.expect(')')
            s.loop += 1
            b = s.block()
            s.loop -= 1
            return mk_while(c, b, t[2])
        if k == 'break' or k == 'continue':
            t = s.adv()
            if s.loop == 0: raise SynErr(t[2])
            s.expect(';')
            sig = BRK if k == 'break' else CNT
            return lambda env: sig
        if k == 'return':
            t = s.adv()
            if not s.infunc: raise SynErr(t[2])
            if s.peek() == ';': e = None
            else: e = s.expr()
            s.expect(';')
            return mk_return(e)
        if k == '{':
            return s.block()
        if k == 'ID':
            start = s.p
            e = s.expr()
            if s.peek() == '=':
                eqpos = s.p
                eqline = s.t[eqpos][2]
                s.p = start
                nt = s.adv()
                idxs = []
                while s.peek() == '[':
                    bt = s.adv()
                    ie = s.expr()
                    s.expect(']')
                    idxs.append((ie, bt[2]))
                if s.p != eqpos: raise SynErr(eqline)
                s.adv()
                rhs = s.expr(); s.expect(';')
                if not idxs:
                    return mk_assign(nt[1], nt[2], rhs)
                last, lline = idxs[-1]
                return mk_iassign(nt[1], nt[2], idxs[:-1], last, lline, rhs)
            s.expect(';')
            return mk_exprstmt(e)
        e = s.expr(); s.expect(';')
        return mk_exprstmt(e)

    def expr(s):
        a = s.and_()
        while s.peek() == '||':
            t = s.adv(); b = s.and_(); a = mk_or(a, b, t[2])
        return a
    def and_(s):
        a = s.eq()
        while s.peek() == '&&':
            t = s.adv(); b = s.eq(); a = mk_and(a, b, t[2])
        return a
    def eq(s):
        a = s.rel()
        k = s.peek()
        if k == '==' or k == '!=':
            t = s.adv(); b = s.rel(); a = mk_eq(k == '!=', a, b, t[2])
        return a
    def rel(s):
        a = s.sum()
        k = s.peek()
        if k in ('<', '<=', '>', '>='):
            t = s.adv(); b = s.sum(); a = mk_rel(k, a, b, t[2])
        return a
    def sum(s):
        a = s.prod()
        while s.peek() in ('+', '-'):
            t = s.adv(); b = s.prod(); a = mk_arith(t[0], a, b, t[2])
        return a
    def prod(s):
        a = s.unary()
        while s.peek() in ('*', '/', '%'):
            t = s.adv(); b = s.unary(); a = mk_arith(t[0], a, b, t[2])
        return a
    def unary(s):
        k = s.peek()
        if k == '-':
            t = s.adv(); a = s.unary(); return mk_neg(a, t[2])
        if k == '!':
            t = s.adv(); a = s.unary(); return mk_not(a, t[2])
        return s.postfix()
    def postfix(s):
        a = s.primary()
        while s.peek() == '[':
            t = s.adv(); i = s.expr(); s.expect(']')
            a = mk_idx(a, i, t[2])
        return a
    def args(s, close):
        if s.peek() == close: return []
        l = [s.expr()]
        while s.peek() == ',':
            s.adv(); l.append(s.expr())
        return l
    def primary(s):
        k = s.peek()
        if k == 'INT':
            t = s.adv(); return mk_const(t[1])
        if k == 'ID':
            t = s.adv()
            if s.peek() == '(':
                s.adv(); a = s.args(')'); s.expect(')')
                return mk_call(s.funcs, t[1], a, t[2])
            return mk_var(t[1], t[2])
        if k == 'array' or k == 'len':
            t = s.adv(); s.expect('('); e = s.expr(); s.expect(')')
            return mk_array(e, t[2]) if k == 'array' else mk_len(e, t[2])
        if k == '(':
            s.adv(); e = s.expr(); s.expect(')'); return e
        if k == '[':
            s.adv(); a = s.args(']'); s.expect(']'); return mk_arr(a)
        s.err()

def main():
    src = sys.stdin.buffer.read().decode('latin-1')
    toks = lex(src)
    lastline = toks[-1][2] if toks else 1
    toks.append(('EOF', None, lastline))
    p = Parser(toks)
    try:
        prog = p.program()
    except SynErr as e:
        sys.stdout.write('SYNTAX ERROR line %d\n' % e.line)
        return
    try:
        prog([{}])
    except RErr as e:
        OUT.append('RUNTIME ERROR line %d: %s' % (e.line, e.kind))
    if OUT:
        sys.stdout.write('\n'.join(OUT) + '\n')

sys.setrecursionlimit(1000000)
try:
    threading.stack_size(512 * 1024 * 1024)
except Exception:
    try:
        threading.stack_size(256 * 1024 * 1024)
    except Exception:
        pass
th = threading.Thread(target=main)
th.start()
th.join()
sys.stdout.flush()
```