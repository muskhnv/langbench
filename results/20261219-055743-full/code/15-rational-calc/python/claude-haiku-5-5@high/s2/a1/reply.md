```python
import sys
import math


class SynErr(Exception):
    pass


class EvalErr(Exception):
    pass


FUNCS = {'floor', 'ceil', 'round', 'abs', 'num', 'den'}


def isdig(c):
    return '0' <= c <= '9'


def isalpha(c):
    return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'


def isalnum(c):
    return isalpha(c) or isdig(c)


def tokenize(s):
    toks = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ' or c == '\t':
            i += 1
            continue
        if isdig(c):
            j = i
            while j < n and isdig(s[j]):
                j += 1
            dot = False
            if j + 1 < n and s[j] == '.' and isdig(s[j + 1]):
                dot = True
                j += 1
                while j < n and isdig(s[j]):
                    j += 1
            toks.append(('NUM', s[i:j], dot))
            i = j
        elif isalpha(c):
            j = i
            while j < n and isalnum(s[j]):
                j += 1
            toks.append(('NAME', s[i:j]))
            i = j
        elif c in '+-*/^()=:':
            toks.append(('OP', c))
            i += 1
        else:
            raise SynErr()
    return toks


def make_num(text):
    if '.' in text:
        ip, fp = text.split('.')
        n = int(ip + fp)
        d = 10 ** len(fp)
    else:
        n = int(text)
        d = 1
    g = math.gcd(n, d)
    if g > 1:
        n //= g
        d //= g
    return n, d


class Parser:
    def __init__(self, toks):
        self.t = toks
        self.p = 0

    def cur(self):
        if self.p < len(self.t):
            return self.t[self.p]
        return None

    def at_op(self, ops):
        tok = self.cur()
        return tok is not None and tok[0] == 'OP' and tok[1] in ops

    def expect_op(self, op):
        tok = self.cur()
        if tok is None or tok[0] != 'OP' or tok[1] != op:
            raise SynErr()
        self.p += 1

    def parse_expr(self):
        node = self.parse_term()
        while self.at_op('+-'):
            op = self.cur()[1]
            self.p += 1
            right = self.parse_term()
            node = ('bin', op, node, right)
        return node

    def parse_term(self):
        node = self.parse_factor()
        while self.at_op('*/'):
            op = self.cur()[1]
            self.p += 1
            right = self.parse_factor()
            node = ('bin', op, node, right)
        return node

    def parse_factor(self):
        if self.at_op('-'):
            self.p += 1
            return ('neg', self.parse_factor())
        return self.parse_power()

    def parse_power(self):
        a = self.parse_atom()
        if self.at_op('^'):
            self.p += 1
            b = self.parse_factor()
            return ('pow', a, b)
        return a

    def parse_atom(self):
        tok = self.cur()
        if tok is None:
            raise SynErr()
        self.p += 1
        if tok[0] == 'NUM':
            n, d = make_num(tok[1])
            return ('num', n, d)
        if tok[0] == 'NAME':
            name = tok[1]
            if name in FUNCS:
                self.expect_op('(')
                e = self.parse_expr()
                self.expect_op(')')
                return ('fn', name, e)
            return ('var', name)
        if tok[0] == 'OP' and tok[1] == '(':
            e = self.parse_expr()
            self.expect_op(')')
            return e
        raise SynErr()


def parse_line(s):
    toks = tokenize(s)
    target = None
    if len(toks) >= 2 and toks[0][0] == 'NAME' and toks[0][1] not in FUNCS \
            and toks[1][0] == 'OP' and toks[1][1] == '=':
        target = toks[0][1]
        parser = Parser(toks[2:])
        ast = parser.parse_expr()
        if parser.cur() is not None:
            raise SynErr()
        return target, ast, None
    parser = Parser(toks)
    ast = parser.parse_expr()
    places = None
    if parser.at_op(':'):
        parser.p += 1
        tok = parser.cur()
        if tok is None or tok[0] != 'NUM' or tok[2]:
            raise SynErr()
        parser.p += 1
        places = int(tok[1])
        if places > 100:
            raise SynErr()
    if parser.cur() is not None:
        raise SynErr()
    return target, ast, places


def ev(node, env):
    kind = node[0]
    if kind == 'num':
        return node[1], node[2]
    if kind == 'var':
        name = node[1]
        if name not in env:
            raise EvalErr("undefined variable " + name)
        return env[name]
    if kind == 'neg':
        a, b = ev(node[1], env)
        return -a, b
    if kind == 'bin':
        op = node[1]
        a, b = ev(node[2], env)
        c, d = ev(node[3], env)
        if op == '+':
            n = a * d + c * b
            m = b * d
        elif op == '-':
            n = a * d - c * b
            m = b * d
        elif op == '*':
            n = a * c
            m = b * d
        else:
            if c == 0:
                raise EvalErr("division by zero")
            n = a * d
            m = b * c
            if m < 0:
                n = -n
                m = -m
        g = math.gcd(n, m)
        if g > 1:
            n //= g
            m //= g
        if m == 0:
            m = 1
        return n, m
    if kind == 'pow':
        a, b = ev(node[1], env)
        e, eq = ev(node[2], env)
        if eq != 1:
            raise EvalErr("non-integer exponent")
        if abs(e) > 1000:
            raise EvalErr("exponent too large")
        if e == 0:
            return 1, 1
        if e > 0:
            return a ** e, b ** e
        if a == 0:
            raise EvalErr("division by zero")
        m = -e
        p = b ** m
        q = a ** m
        if q < 0:
            p = -p
            q = -q
        return p, q
    if kind == 'fn':
        name = node[1]
        a, b = ev(node[2], env)
        if name == 'floor':
            return a // b, 1
        if name == 'ceil':
            return -((-a) // b), 1
        if name == 'round':
            sign = -1 if a < 0 else 1
            t = (2 * abs(a) + b) // (2 * b)
            return sign * t, 1
        if name == 'abs':
            return abs(a), b
        if name == 'num':
            return a, 1
        if name == 'den':
            return b, 1
    raise EvalErr("internal")


def fmt(v):
    p, q = v
    if q == 1:
        return str(p)
    return str(p) + "/" + str(q)


def fmtk(v, k):
    a, b = v
    scale = 10 ** k
    num = a * scale
    den = b
    sign = -1 if num < 0 else 1
    t = sign * ((2 * abs(num) + den) // (2 * den))
    s = abs(t)
    ip = s // scale
    prefix = '-' if t < 0 else ''
    if k == 0:
        return prefix + str(ip)
    fp = s % scale
    fs = str(fp)
    fs = '0' * (k - len(fs)) + fs
    return prefix + str(ip) + "." + fs


def main():
    try:
        sys.set_int_max_str_digits(0)
    except AttributeError:
        pass
    sys.setrecursionlimit(20000)
    data = sys.stdin.read()
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    env = {}
    out = []
    for line in lines:
        s = line.rstrip('\r')
        if s.strip(' \t') == '':
            continue
        try:
            target, ast, places = parse_line(s)
        except SynErr:
            out.append("ERROR syntax")
            continue
        try:
            val = ev(ast, env)
        except EvalErr as e:
            out.append("ERROR " + str(e))
            continue
        if target is not None:
            env[target] = val
            out.append(fmt(val))
        elif places is not None:
            out.append(fmtk(val, places))
        else:
            out.append(fmt(val))
    if out:
        sys.stdout.write("\n".join(out) + "\n")


main()
```