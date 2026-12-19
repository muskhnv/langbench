```python
import sys
from fractions import Fraction


class SynErr(Exception):
    pass


class EvalErr(Exception):
    pass


FUNCS = {'floor', 'ceil', 'round', 'abs', 'num', 'den'}


def tokenize(line):
    toks = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == ' ' or c == '\t':
            i += 1
            continue
        if '0' <= c <= '9':
            j = i
            while j < n and '0' <= line[j] <= '9':
                j += 1
            if j + 1 < n and line[j] == '.' and '0' <= line[j + 1] <= '9':
                j += 1
                while j < n and '0' <= line[j] <= '9':
                    j += 1
            toks.append(('NUM', line[i:j]))
            i = j
            continue
        if ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_':
            j = i + 1
            while j < n:
                d = line[j]
                if ('a' <= d <= 'z') or ('A' <= d <= 'Z') or d == '_' or ('0' <= d <= '9'):
                    j += 1
                else:
                    break
            toks.append(('NAME', line[i:j]))
            i = j
            continue
        if c in '+-*/^()=:':
            toks.append(('OP', c))
            i += 1
            continue
        raise SynErr()
    return toks


def parse_num(text):
    ip, _, fp = text.partition('.')
    return Fraction(int(ip + fp), 10 ** len(fp))


class Parser:
    def __init__(self, toks, pos=0):
        self.t = toks
        self.p = pos

    def peek(self):
        return self.t[self.p] if self.p < len(self.t) else None

    def isop(self, c):
        tk = self.peek()
        return tk is not None and tk[0] == 'OP' and tk[1] == c

    def end(self):
        if self.p != len(self.t):
            raise SynErr()

    def expr(self):
        node = self.term()
        while self.isop('+') or self.isop('-'):
            op = self.t[self.p][1]
            self.p += 1
            r = self.term()
            node = ('bin', op, node, r)
        return node

    def term(self):
        node = self.factor()
        while self.isop('*') or self.isop('/'):
            op = self.t[self.p][1]
            self.p += 1
            r = self.factor()
            node = ('bin', op, node, r)
        return node

    def factor(self):
        if self.isop('-'):
            self.p += 1
            return ('neg', self.factor())
        return self.power()

    def power(self):
        a = self.atom()
        if self.isop('^'):
            self.p += 1
            b = self.factor()
            return ('pow', a, b)
        return a

    def atom(self):
        tk = self.peek()
        if tk is None:
            raise SynErr()
        kind, val = tk
        if kind == 'NUM':
            self.p += 1
            return ('num', parse_num(val))
        if kind == 'NAME':
            self.p += 1
            if val in FUNCS:
                if not self.isop('('):
                    raise SynErr()
                self.p += 1
                e = self.expr()
                if not self.isop(')'):
                    raise SynErr()
                self.p += 1
                return ('func', val, e)
            return ('var', val)
        if kind == 'OP' and val == '(':
            self.p += 1
            e = self.expr()
            if not self.isop(')'):
                raise SynErr()
            self.p += 1
            return e
        raise SynErr()


def parse(toks):
    if not toks:
        raise SynErr()
    if len(toks) >= 2 and toks[0][0] == 'NAME' and toks[0][1] not in FUNCS \
            and toks[1] == ('OP', '='):
        p = Parser(toks, 2)
        e = p.expr()
        p.end()
        return ('assign', toks[0][1], e, None)
    p = Parser(toks, 0)
    e = p.expr()
    if p.isop(':'):
        p.p += 1
        tk = p.peek()
        if tk is None or tk[0] != 'NUM' or '.' in tk[1]:
            raise SynErr()
        k = int(tk[1])
        if k > 100:
            raise SynErr()
        p.p += 1
        p.end()
        return ('places', None, e, k)
    p.end()
    return ('expr', None, e, None)


def round_half_away(fr):
    p = fr.numerator
    q = fr.denominator
    if p >= 0:
        return (2 * p + q) // (2 * q)
    return -((2 * (-p) + q) // (2 * q))


def fpow(base, e):
    # e is an int with |e| <= 1000
    if e == 0:
        return Fraction(1)
    p = base.numerator
    q = base.denominator
    if e > 0:
        return Fraction(p ** e, q ** e)
    m = -e
    return Fraction(q ** m, p ** m)


def ev(node, env):
    k = node[0]
    if k == 'num':
        return node[1]
    if k == 'var':
        name = node[1]
        if name not in env:
            raise EvalErr("undefined variable " + name)
        return env[name]
    if k == 'neg':
        return -ev(node[1], env)
    if k == 'func':
        f = node[1]
        v = ev(node[2], env)
        if f == 'floor':
            return Fraction(v.numerator // v.denominator)
        if f == 'ceil':
            return Fraction(-((-v.numerator) // v.denominator))
        if f == 'round':
            return Fraction(round_half_away(v))
        if f == 'abs':
            return abs(v)
        if f == 'num':
            return Fraction(v.numerator)
        if f == 'den':
            return Fraction(v.denominator)
        raise SynErr()
    if k == 'bin':
        op = node[1]
        l = ev(node[2], env)
        r = ev(node[3], env)
        if op == '+':
            return l + r
        if op == '-':
            return l - r
        if op == '*':
            return l * r
        if op == '/':
            if r == 0:
                raise EvalErr("division by zero")
            return l / r
        raise SynErr()
    if k == 'pow':
        base = ev(node[1], env)
        e = ev(node[2], env)
        if e.denominator != 1:
            raise EvalErr("non-integer exponent")
        ei = e.numerator
        if abs(ei) > 1000:
            raise EvalErr("exponent too large")
        if ei == 0:
            return Fraction(1)
        if base == 0 and ei < 0:
            raise EvalErr("division by zero")
        return fpow(base, ei)
    raise SynErr()


def fmt(v):
    if v.denominator == 1:
        return str(v.numerator)
    return "%d/%d" % (v.numerator, v.denominator)


def fmt_places(v, K):
    scale = 10 ** K
    n = round_half_away(v * scale)
    sign = '-' if n < 0 else ''
    a = abs(n)
    ip = a // scale
    if K == 0:
        return sign + str(ip)
    fp = a % scale
    return "%s%d.%0*d" % (sign, ip, K, fp)


def main():
    if hasattr(sys, 'set_int_max_str_digits'):
        sys.set_int_max_str_digits(0)
    sys.setrecursionlimit(20000)
    data = sys.stdin.read()
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    env = {}
    out = []
    for raw in lines:
        line = raw[:-1] if raw.endswith('\r') else raw
        if line.strip(' \t') == '':
            continue
        try:
            toks = tokenize(line)
            kind, name, node, places = parse(toks)
        except SynErr:
            out.append("ERROR syntax")
            continue
        try:
            v = ev(node, env)
            if kind == 'assign':
                env[name] = v
                out.append(fmt(v))
            elif kind == 'places':
                out.append(fmt_places(v, places))
            else:
                out.append(fmt(v))
        except EvalErr as e:
            out.append("ERROR " + str(e))
        except SynErr:
            out.append("ERROR syntax")
    if out:
        sys.stdout.write("\n".join(out) + "\n")
    sys.exit(0)


if __name__ == '__main__':
    main()
```