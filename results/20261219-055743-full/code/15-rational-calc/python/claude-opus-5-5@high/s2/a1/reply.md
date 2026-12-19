The program parses each line with a recursive-descent parser that follows the grammar, then evaluates the result with exact `Fraction` arithmetic.

- **Speed:** `Fraction` reduces with `math.gcd`, which is fast enough for 2000-digit fractions. No custom GCD is needed.
- **Big numbers:** Python 3.12 refuses to convert integers longer than 4300 digits to text unless told otherwise. The program lifts that limit with `sys.set_int_max_str_digits(0)`. The stated limits stay below it anyway.
- **Order of checks:**
  - The tokenizer and parser together reject any line that doesn't match the grammar before anything is evaluated, so a syntax error never changes a variable.
  - Evaluation goes left to right, depth first, and stops at the first error.
  - The `^` checks run in the required order: non-integer, then too large, then division by zero.
- **Rounding:** `round` and the `: K` form use integer floor arithmetic on the numerator and denominator, with halves going away from zero.
- **Line endings:** only the trailing `\n` is stripped. A stray `\r` is treated as an invalid character, as the spec says.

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
    vars_ = {}
    out = []

    class SynErr(Exception):
        pass

    class EvErr(Exception):
        pass

    def isletter(c):
        return ('a' <= c <= 'z') or ('A' <= c <= 'Z') or c == '_'

    def isdigit(c):
        return '0' <= c <= '9'

    def tokenize(s):
        toks = []
        i = 0
        n = len(s)
        while i < n:
            c = s[i]
            if c == ' ' or c == '\t':
                i += 1
                continue
            if isdigit(c):
                j = i
                while j < n and isdigit(s[j]):
                    j += 1
                ip = s[i:j]
                fp = ''
                if j + 1 < n and s[j] == '.' and isdigit(s[j + 1]):
                    k = j + 1
                    while k < n and isdigit(s[k]):
                        k += 1
                    fp = s[j + 1:k]
                    j = k
                toks.append(('NUM', ip, fp))
                i = j
                continue
            if isletter(c):
                j = i
                while j < n and (isletter(s[j]) or isdigit(s[j])):
                    j += 1
                toks.append(('NAME', s[i:j]))
                i = j
                continue
            if c in '+-*/^()=:':
                toks.append((c,))
                i += 1
                continue
            raise SynErr()
        return toks

    def parse_line(toks):
        pos = [0]
        N = len(toks)

        def peek():
            if pos[0] < N:
                return toks[pos[0]][0]
            return None

        def expr():
            node = term()
            while peek() in ('+', '-'):
                op = toks[pos[0]][0]
                pos[0] += 1
                r = term()
                node = (op, node, r)
            return node

        def term():
            node = factor()
            while peek() in ('*', '/'):
                op = toks[pos[0]][0]
                pos[0] += 1
                r = factor()
                node = (op, node, r)
            return node

        def factor():
            if peek() == '-':
                pos[0] += 1
                return ('neg', factor())
            return power()

        def power():
            a = atom()
            if peek() == '^':
                pos[0] += 1
                b = factor()
                return ('^', a, b)
            return a

        def atom():
            t = peek()
            if t == 'NUM':
                tk = toks[pos[0]]
                pos[0] += 1
                ip, fp = tk[1], tk[2]
                if fp:
                    v = Fraction(int(ip + fp), 10 ** len(fp))
                else:
                    v = Fraction(int(ip))
                return ('const', v)
            if t == 'NAME':
                name = toks[pos[0]][1]
                pos[0] += 1
                if name in FUNCS:
                    if peek() != '(':
                        raise SynErr()
                    pos[0] += 1
                    e = expr()
                    if peek() != ')':
                        raise SynErr()
                    pos[0] += 1
                    return ('func', name, e)
                return ('var', name)
            if t == '(':
                pos[0] += 1
                e = expr()
                if peek() != ')':
                    raise SynErr()
                pos[0] += 1
                return e
            raise SynErr()

        if N >= 2 and toks[0][0] == 'NAME' and toks[0][1] not in FUNCS and toks[1][0] == '=':
            pos[0] = 2
            e = expr()
            if pos[0] != N:
                raise SynErr()
            return ('assign', toks[0][1], e)
        e = expr()
        if pos[0] == N:
            return ('expr', e)
        if peek() == ':':
            pos[0] += 1
            if peek() != 'NUM':
                raise SynErr()
            tk = toks[pos[0]]
            pos[0] += 1
            if tk[2]:
                raise SynErr()
            k = int(tk[1])
            if k > 100:
                raise SynErr()
            if pos[0] != N:
                raise SynErr()
            return ('places', e, k)
        raise SynErr()

    def rnd(a):
        p, q = a.numerator, a.denominator
        if p >= 0:
            return (2 * p + q) // (2 * q)
        return -((2 * (-p) + q) // (2 * q))

    def ev(node):
        t = node[0]
        if t == 'const':
            return node[1]
        if t == 'var':
            nm = node[1]
            if nm not in vars_:
                raise EvErr('undefined variable ' + nm)
            return vars_[nm]
        if t == 'neg':
            return -ev(node[1])
        if t == 'func':
            a = ev(node[2])
            f = node[1]
            if f == 'floor':
                return Fraction(a.numerator // a.denominator)
            if f == 'ceil':
                return Fraction(-((-a.numerator) // a.denominator))
            if f == 'round':
                return Fraction(rnd(a))
            if f == 'abs':
                return abs(a)
            if f == 'num':
                return Fraction(a.numerator)
            return Fraction(a.denominator)
        a = ev(node[1])
        b = ev(node[2])
        if t == '+':
            return a + b
        if t == '-':
            return a - b
        if t == '*':
            return a * b
        if t == '/':
            if b == 0:
                raise EvErr('division by zero')
            return a / b
        # power
        if b.denominator != 1:
            raise EvErr('non-integer exponent')
        e = b.numerator
        if abs(e) > 1000:
            raise EvErr('exponent too large')
        if e == 0:
            return Fraction(1)
        if e < 0:
            if a == 0:
                raise EvErr('division by zero')
            return Fraction(a.denominator ** (-e), a.numerator ** (-e))
        return Fraction(a.numerator ** e, a.denominator ** e) if True else None

    def fmt(v):
        if v.denominator == 1:
            return str(v.numerator)
        return str(v.numerator) + '/' + str(v.denominator)

    for line in data:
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
                vars_[st[1]] = v
                out.append(fmt(v))
            elif st[0] == 'expr':
                v = ev(st[1])
                out.append(fmt(v))
            else:
                v = ev(st[1])
                k = st[2]
                r = rnd(v * (10 ** k))
                neg = r < 0
                m = -r if neg else r
                s = str(m)
                if k > 0:
                    s = s.rjust(k + 1, '0')
                    s = s[:-k] + '.' + s[-k:]
                out.append(('-' if neg else '') + s)
        except EvErr as ex:
            out.append('ERROR ' + str(ex))
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

main()
```