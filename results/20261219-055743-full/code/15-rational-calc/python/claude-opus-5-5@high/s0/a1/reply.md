The program parses each line into a syntax tree first, then evaluates it, so a syntax error is reported before any evaluation happens. All arithmetic uses `fractions.Fraction`, which keeps every value in lowest terms with a positive denominator.

**Tokens and parsing**
- NUMBER: a `.` joins a number only when a digit follows it. Otherwise it counts as an invalid character, which is a syntax error.
- NAME: function names become `FUNC` tokens and can only appear as `f(...)`.
- A line is an assignment only when it starts with a non-function NAME followed by `=`. Any other `=` is a syntax error.
- `PLACES` must be a NUMBER with no `.` and a value of at most 100.
- Only the trailing `\n` is removed. A `\r` or any other stray character makes the line a syntax error.

**Evaluation rules**
- The base of `^` is evaluated before the exponent. The exponent is then checked in the required order: non-integer, then |b| > 1000, then a zero base with a negative exponent.
- `round` and `: K` share one helper that rounds exact halves away from zero: `(2|p| + q) // (2q)`, with the sign put back afterwards.
- A failed assignment leaves the variable as it was.

**Speed and limits**
- Python's built-in `math.gcd` reduces 2000-digit fractions fast enough for the limits.
- The integer-to-string digit limit is lifted so long values print correctly.
- The recursion limit is raised to cover 50 nested parentheses and long chains of unary minus.

```python
import sys
from fractions import Fraction

sys.setrecursionlimit(20000)
try:
    sys.set_int_max_str_digits(0)
except Exception:
    pass

FUNCS = {"floor", "ceil", "round", "abs", "num", "den"}

class SynErr(Exception):
    pass

class EvalErr(Exception):
    pass

def tokenize(s):
    toks = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ' or c == '\t':
            i += 1
            continue
        if '0' <= c <= '9':
            j = i
            while j < n and '0' <= s[j] <= '9':
                j += 1
            ip = s[i:j]
            if j + 1 < n and s[j] == '.' and '0' <= s[j+1] <= '9':
                k = j + 1
                while k < n and '0' <= s[k] <= '9':
                    k += 1
                fp = s[j+1:k]
                toks.append(('NUM', (ip, fp)))
                i = k
            else:
                toks.append(('NUM', (ip, None)))
                i = j
            continue
        if c.isascii() and (c.isalpha() or c == '_'):
            j = i
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] == '_'):
                j += 1
            name = s[i:j]
            toks.append(('FUNC' if name in FUNCS else 'NAME', name))
            i = j
            continue
        if c in '+-*/^()=:':
            toks.append((c, c))
            i += 1
            continue
        raise SynErr()
    return toks

class Parser:
    def __init__(self, toks):
        self.t = toks
        self.p = 0
    def peek(self):
        if self.p < len(self.t):
            return self.t[self.p][0]
        return None
    def next(self):
        if self.p >= len(self.t):
            raise SynErr()
        tk = self.t[self.p]
        self.p += 1
        return tk
    def expect(self, k):
        tk = self.next()
        if tk[0] != k:
            raise SynErr()
        return tk
    def expr(self):
        node = self.term()
        while self.peek() in ('+', '-'):
            op = self.next()[0]
            r = self.term()
            node = ('bin', op, node, r)
        return node
    def term(self):
        node = self.factor()
        while self.peek() in ('*', '/'):
            op = self.next()[0]
            r = self.factor()
            node = ('bin', op, node, r)
        return node
    def factor(self):
        if self.peek() == '-':
            self.next()
            return ('neg', self.factor())
        return self.power()
    def power(self):
        a = self.atom()
        if self.peek() == '^':
            self.next()
            b = self.factor()
            return ('bin', '^', a, b)
        return a
    def atom(self):
        tk = self.next()
        k = tk[0]
        if k == 'NUM':
            ip, fp = tk[1]
            if fp is None:
                return ('const', Fraction(int(ip)))
            return ('const', Fraction(int(ip + fp), 10 ** len(fp)))
        if k == 'NAME':
            return ('var', tk[1])
        if k == 'FUNC':
            self.expect('(')
            e = self.expr()
            self.expect(')')
            return ('func', tk[1], e)
        if k == '(':
            e = self.expr()
            self.expect(')')
            return e
        raise SynErr()

def rnd(v):
    p, q = v.numerator, v.denominator
    a = (2 * abs(p) + q) // (2 * q)
    return -a if p < 0 else a

def ev(node, env):
    t = node[0]
    if t == 'const':
        return node[1]
    if t == 'var':
        if node[1] not in env:
            raise EvalErr("undefined variable " + node[1])
        return env[node[1]]
    if t == 'neg':
        return -ev(node[1], env)
    if t == 'func':
        v = ev(node[2], env)
        f = node[1]
        p, q = v.numerator, v.denominator
        if f == 'floor':
            return Fraction(p // q)
        if f == 'ceil':
            return Fraction(-((-p) // q))
        if f == 'round':
            return Fraction(rnd(v))
        if f == 'abs':
            return abs(v)
        if f == 'num':
            return Fraction(p)
        if f == 'den':
            return Fraction(q)
    if t == 'bin':
        op = node[1]
        a = ev(node[2], env)
        b = ev(node[3], env)
        if op == '+':
            return a + b
        if op == '-':
            return a - b
        if op == '*':
            return a * b
        if op == '/':
            if b == 0:
                raise EvalErr("division by zero")
            return a / b
        if op == '^':
            if b.denominator != 1:
                raise EvalErr("non-integer exponent")
            e = b.numerator
            if abs(e) > 1000:
                raise EvalErr("exponent too large")
            if e == 0:
                return Fraction(1)
            if e < 0:
                if a == 0:
                    raise EvalErr("division by zero")
                r = a ** (-e)
                return 1 / r
            return a ** e
    raise SynErr()

def fmt(v):
    if v.denominator == 1:
        return str(v.numerator)
    return "%d/%d" % (v.numerator, v.denominator)

def fmtk(v, K):
    r = rnd(v * (10 ** K))
    neg = r < 0
    s = str(abs(r))
    if K > 0:
        s = s.rjust(K + 1, '0')
        s = s[:-K] + '.' + s[-K:]
    return ('-' if neg else '') + s

def main():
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
            toks = tokenize(line)
            P = Parser(toks)
            assign = None
            places = None
            if len(toks) >= 2 and toks[0][0] == 'NAME' and toks[1][0] == '=':
                assign = toks[0][1]
                P.p = 2
                tree = P.expr()
                if P.p != len(toks):
                    raise SynErr()
            else:
                tree = P.expr()
                if P.peek() == ':':
                    P.next()
                    tk = P.expect('NUM')
                    ip, fp = tk[1]
                    if fp is not None:
                        raise SynErr()
                    k = int(ip)
                    if k > 100:
                        raise SynErr()
                    places = k
                if P.p != len(toks):
                    raise SynErr()
        except SynErr:
            out.append("ERROR syntax")
            continue
        try:
            v = ev(tree, env)
        except EvalErr as e:
            out.append("ERROR " + str(e))
            continue
        if assign is not None:
            env[assign] = v
            out.append(fmt(v))
        elif places is not None:
            out.append(fmtk(v, places))
        else:
            out.append(fmt(v))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))

main()
```