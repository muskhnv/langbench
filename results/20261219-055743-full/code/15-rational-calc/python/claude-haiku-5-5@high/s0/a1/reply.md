```python
import sys
import math

FUNCS = frozenset(['floor', 'ceil', 'round', 'abs', 'num', 'den'])
DIG = frozenset('0123456789')
LET = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_')
IDCH = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789')
OPS = frozenset('+-*/^()=:')


class SynErr(Exception):
    pass


class EvalErr(Exception):
    pass


def make(p, q):
    if q < 0:
        p = -p
        q = -q
    g = math.gcd(p, q)
    if g > 1:
        p //= g
        q //= g
    return (p, q)


def tokenize(line):
    toks = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == ' ' or c == '\t':
            i += 1
            continue
        if c in DIG:
            j = i
            while j < n and line[j] in DIG:
                j += 1
            int_s = line[i:j]
            frac_s = ''
            hasdot = False
            if j + 1 < n and line[j] == '.' and line[j + 1] in DIG:
                k = j + 1
                while k < n and line[k] in DIG:
                    k += 1
                frac_s = line[j + 1:k]
                hasdot = True
                j = k
            toks.append(('NUM', int_s, frac_s, hasdot))
            i = j
            continue
        if c in LET:
            j = i + 1
            while j < n and line[j] in IDCH:
                j += 1
            toks.append(('NAME', line[i:j]))
            i = j
            continue
        if c in OPS:
            toks.append(('OP', c))
            i += 1
            continue
        raise SynErr()
    toks.append(('EOF',))
    return toks


class Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0

    def is_op(self, ch):
        t = self.t[self.i]
        return t[0] == 'OP' and t[1] == ch

    def expr(self):
        node = self.term()
        while self.is_op('+') or self.is_op('-'):
            op = self.t[self.i][1]
            self.i += 1
            r = self.term()
            node = ('bin', op, node, r)
        return node

    def term(self):
        node = self.factor()
        while self.is_op('*') or self.is_op('/'):
            op = self.t[self.i][1]
            self.i += 1
            r = self.factor()
            node = ('bin', op, node, r)
        return node

    def factor(self):
        if self.is_op('-'):
            self.i += 1
            return ('neg', self.factor())
        return self.power()

    def power(self):
        a = self.atom()
        if self.is_op('^'):
            self.i += 1
            b = self.factor()
            return ('pow', a, b)
        return a

    def atom(self):
        tok = self.t[self.i]
        if tok[0] == 'NUM':
            self.i += 1
            int_s, frac_s = tok[1], tok[2]
            nn = int(int_s + frac_s)
            dd = 10 ** len(frac_s)
            p, q = make(nn, dd)
            return ('num', p, q)
        if tok[0] == 'NAME':
            name = tok[1]
            self.i += 1
            if name in FUNCS:
                if not self.is_op('('):
                    raise SynErr()
                self.i += 1
                e = self.expr()
                if not self.is_op(')'):
                    raise SynErr()
                self.i += 1
                return ('func', name, e)
            return ('var', name)
        if tok[0] == 'OP' and tok[1] == '(':
            self.i += 1
            e = self.expr()
            if not self.is_op(')'):
                raise SynErr()
            self.i += 1
            return e
        raise SynErr()


def parse_line(line):
    toks = tokenize(line)
    p = Parser(toks)
    target = None
    if toks[0][0] == 'NAME' and toks[0][1] not in FUNCS and toks[1] == ('OP', '='):
        target = toks[0][1]
        p.i = 2
    node = p.expr()
    places = None
    if target is None and p.is_op(':'):
        p.i += 1
        t = toks[p.i]
        if t[0] != 'NUM' or t[3] or int(t[1]) > 100:
            raise SynErr()
        places = int(t[1])
        p.i += 1
    if toks[p.i][0] != 'EOF':
        raise SynErr()
    return target, node, places


def add(a, b):
    return make(a[0] * b[1] + b[0] * a[1], a[1] * b[1])


def sub(a, b):
    return make(a[0] * b[1] - b[0] * a[1], a[1] * b[1])


def mul(a, b):
    return make(a[0] * b[0], a[1] * b[1])


def div(a, b):
    if b[0] == 0:
        raise EvalErr('division by zero')
    return make(a[0] * b[1], a[1] * b[0])


def power(a, b):
    if b[1] != 1:
        raise EvalErr('non-integer exponent')
    e = b[0]
    if abs(e) > 1000:
        raise EvalErr('exponent too large')
    p, q = a
    if e == 0:
        return (1, 1)
    if e > 0:
        return (p ** e, q ** e)
    if p == 0:
        raise EvalErr('division by zero')
    n = -e
    num = q ** n
    den = abs(p) ** n
    if p < 0 and n % 2 == 1:
        num = -num
    return (num, den)


def ev(node, env):
    k = node[0]
    if k == 'num':
        return (node[1], node[2])
    if k == 'var':
        v = env.get(node[1])
        if v is None:
            raise EvalErr('undefined variable ' + node[1])
        return v
    if k == 'neg':
        p, q = ev(node[1], env)
        return (-p, q)
    if k == 'bin':
        op = node[1]
        a = ev(node[2], env)
        b = ev(node[3], env)
        if op == '+':
            return add(a, b)
        if op == '-':
            return sub(a, b)
        if op == '*':
            return mul(a, b)
        return div(a, b)
    if k == 'pow':
        a = ev(node[1], env)
        b = ev(node[2], env)
        return power(a, b)
    if k == 'func':
        f = node[1]
        p, q = ev(node[2], env)
        if f == 'floor':
            return (p // q, 1)
        if f == 'ceil':
            return (-((-p) // q), 1)
        if f == 'round':
            m = abs(p)
            n = (2 * m + q) // (2 * q)
            if p < 0:
                n = -n
            return (n, 1)
        if f == 'abs':
            return (abs(p), q)
        if f == 'num':
            return (p, 1)
        if f == 'den':
            return (q, 1)
    raise EvalErr('internal')


def fmt(val):
    p, q = val
    if q == 1:
        return str(p)
    return str(p) + '/' + str(q)


def fmt_places(val, K):
    p, q = val
    m = abs(p) * (10 ** K)
    n = m // q
    if 2 * (m - n * q) >= q:
        n += 1
    neg = p < 0 and n > 0
    s = str(n)
    if K > 0:
        s = s.rjust(K + 1, '0')
        s = s[:-K] + '.' + s[-K:]
    return ('-' if neg else '') + s


def main():
    try:
        sys.set_int_max_str_digits(0)
    except AttributeError:
        pass
    sys.setrecursionlimit(20000)
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    env = {}
    out = []
    for line in lines:
        if line.strip(' \t') == '':
            continue
        try:
            target, node, places = parse_line(line)
        except SynErr:
            out.append('ERROR syntax')
            continue
        try:
            val = ev(node, env)
        except EvalErr as e:
            out.append('ERROR ' + str(e))
            continue
        if target is not None:
            env[target] = val
        if places is None:
            out.append(fmt(val))
        else:
            out.append(fmt_places(val, places))
    if out:
        sys.stdout.write('\n'.join(out) + '\n')
    sys.stdout.flush()


main()
```