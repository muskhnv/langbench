The program checks each line against the grammar first, building a small expression tree. Only if the whole line parses does it evaluate the tree, so a syntax error never changes any variable.

- **Values:** they are `fractions.Fraction` objects. These stay in lowest terms using Python's built-in `math.gcd`, which is fast enough for 2000-digit reductions.
- **Long numbers:** the integer-to-string digit limit is lifted so values of any length can be printed.
- **Tokenizing:** a `.` belongs to a NUMBER only when a digit follows it. Any character outside the allowed set makes the line a syntax error. A reserved function name may only be used as `f(...)`.
- **Errors:** evaluation goes left to right, depth first, and the first error found is raised and printed. For `^` the checks run in the required order: non-integer, then too large, then division by zero. A failed assignment leaves the variable as it was.
- **Rounding:** halves are rounded away from zero for both `round(a)` and the `: K` form. A value that rounds to zero never gets a minus sign.
- **Line endings:** a trailing `\r` is stripped from each line. This is a judgment call; the spec only says lines end with `\n`.

```python
import sys
from fractions import Fraction

def main():
    try:
        sys.set_int_max_str_digits(0)
    except Exception:
        pass
    sys.setrecursionlimit(20000)
    data = sys.stdin.read().split('\n')
    if data and data[-1] == '':
        data.pop()
    FUNCS = {'floor', 'ceil', 'round', 'abs', 'num', 'den'}
    OPS = set('+-*/^()=:')
    variables = {}
    out = []

    class SynErr(Exception):
        pass

    class EvalErr(Exception):
        def __init__(self, msg):
            self.msg = msg

    def tokenize(s):
        toks = []
        i = 0
        n = len(s)
        while i < n:
            c = s[i]
            if c == ' ' or c == '\t':
                i += 1
            elif c.isdigit() and c.isascii():
                j = i
                while j < n and s[j].isdigit() and s[j].isascii():
                    j += 1
                ip = s[i:j]
                fp = ''
                if j + 1 < n and s[j] == '.' and s[j+1].isdigit() and s[j+1].isascii():
                    k = j + 1
                    while k < n and s[k].isdigit() and s[k].isascii():
                        k += 1
                    fp = s[j+1:k]
                    toks.append(('NUM', ip, fp))
                    i = k
                else:
                    toks.append(('NUM', ip, None))
                    i = j
            elif (c.isascii() and c.isalpha()) or c == '_':
                j = i
                while j < n and ((s[j].isascii() and s[j].isalnum()) or s[j] == '_'):
                    j += 1
                toks.append(('NAME', s[i:j]))
                i = j
            elif c in OPS:
                toks.append(('OP', c))
                i += 1
            else:
                raise SynErr()
        return toks

    def numval(t):
        ip, fp = t[1], t[2]
        if fp is None:
            return Fraction(int(ip))
        return Fraction(int(ip + fp), 10 ** len(fp))

    def parse_line(toks):
        pos = [0]
        L = len(toks)

        def peek():
            return toks[pos[0]] if pos[0] < L else None

        def isop(t, c):
            return t is not None and t[0] == 'OP' and t[1] == c

        def expr():
            node = term()
            while True:
                t = peek()
                if isop(t, '+') or isop(t, '-'):
                    pos[0] += 1
                    r = term()
                    node = (t[1], node, r)
                else:
                    return node

        def term():
            node = factor()
            while True:
                t = peek()
                if isop(t, '*') or isop(t, '/'):
                    pos[0] += 1
                    r = factor()
                    node = (t[1], node, r)
                else:
                    return node

        def factor():
            t = peek()
            if isop(t, '-'):
                pos[0] += 1
                return ('neg', factor())
            return power()

        def power():
            a = atom()
            t = peek()
            if isop(t, '^'):
                pos[0] += 1
                e = factor()
                return ('^', a, e)
            return a

        def atom():
            t = peek()
            if t is None:
                raise SynErr()
            if t[0] == 'NUM':
                pos[0] += 1
                return ('num', numval(t))
            if t[0] == 'NAME':
                pos[0] += 1
                if t[1] in FUNCS:
                    if not isop(peek(), '('):
                        raise SynErr()
                    pos[0] += 1
                    e = expr()
                    if not isop(peek(), ')'):
                        raise SynErr()
                    pos[0] += 1
                    return ('func', t[1], e)
                return ('var', t[1])
            if isop(t, '('):
                pos[0] += 1
                e = expr()
                if not isop(peek(), ')'):
                    raise SynErr()
                pos[0] += 1
                return e
            raise SynErr()

        # statement
        if L >= 2 and toks[0][0] == 'NAME' and toks[0][1] not in FUNCS and isop(toks[1], '='):
            pos[0] = 2
            e = expr()
            if pos[0] != L:
                raise SynErr()
            return ('assign', toks[0][1], e)
        e = expr()
        if pos[0] == L:
            return ('expr', e)
        if isop(peek(), ':'):
            pos[0] += 1
            t = peek()
            if t is None or t[0] != 'NUM' or t[2] is not None:
                raise SynErr()
            k = int(t[1])
            if k > 100:
                raise SynErr()
            pos[0] += 1
            if pos[0] != L:
                raise SynErr()
            return ('places', e, k)
        raise SynErr()

    def ev(node):
        typ = node[0]
        if typ == 'num':
            return node[1]
        if typ == 'var':
            v = variables.get(node[1])
            if v is None:
                raise EvalErr('undefined variable ' + node[1])
            return v
        if typ == 'neg':
            return -ev(node[1])
        if typ == 'func':
            a = ev(node[2])
            f = node[1]
            p, q = a.numerator, a.denominator
            if f == 'floor':
                return Fraction(p // q)
            if f == 'ceil':
                return Fraction(-((-p) // q))
            if f == 'round':
                return Fraction(rnd(p, q))
            if f == 'abs':
                return abs(a)
            if f == 'num':
                return Fraction(p)
            return Fraction(q)
        if typ == '^':
            a = ev(node[1])
            b = ev(node[2])
            if b.denominator != 1:
                raise EvalErr('non-integer exponent')
            e = b.numerator
            if abs(e) > 1000:
                raise EvalErr('exponent too large')
            if e < 0 and a == 0:
                raise EvalErr('division by zero')
            if e == 0:
                return Fraction(1)
            return a ** e
        a = ev(node[1])
        b = ev(node[2])
        if typ == '+':
            return a + b
        if typ == '-':
            return a - b
        if typ == '*':
            return a * b
        if b == 0:
            raise EvalErr('division by zero')
        return a / b

    def rnd(p, q):
        if p >= 0:
            return (2 * p + q) // (2 * q)
        return -((2 * (-p) + q) // (2 * q))

    def fmt(v):
        if v.denominator == 1:
            return str(v.numerator)
        return str(v.numerator) + '/' + str(v.denominator)

    for line in data:
        if line.endswith('\r'):
            line = line[:-1]
        if line.strip(' \t') == '':
            continue
        try:
            toks = tokenize(line)
            st = parse_line(toks)
        except SynErr:
            out.append('ERROR syntax')
            continue
        try:
            if st[0] == 'assign':
                v = ev(st[2])
                variables[st[1]] = v
                out.append(fmt(v))
            elif st[0] == 'expr':
                out.append(fmt(ev(st[1])))
            else:
                v = ev(st[1])
                k = st[2]
                pk = 10 ** k
                n = rnd(v.numerator * pk, v.denominator)
                neg = n < 0
                m = -n if neg else n
                ip = m // pk
                s = ('-' if neg else '') + str(ip)
                if k > 0:
                    fr = str(m % pk).rjust(k, '0')
                    s += '.' + fr
                out.append(s)
        except EvalErr as ex:
            out.append('ERROR ' + ex.msg)
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

main()
```