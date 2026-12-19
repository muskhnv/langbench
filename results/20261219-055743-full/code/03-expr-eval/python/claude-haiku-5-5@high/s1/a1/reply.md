```python
import sys

sys.setrecursionlimit(100000)


class Syn(Exception):
    pass


def tokenize(line):
    toks = []
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if c == ' ' or c == '\t':
            i += 1
        elif '0' <= c <= '9':
            j = i
            while j < n and '0' <= line[j] <= '9':
                j += 1
            s = line[i:j].lstrip('0')
            if s == '':
                s = '0'
            toks.append(('n', int(s)))
            i = j
        elif c in '+-*/%()':
            toks.append(c)
            i += 1
        else:
            raise Syn()
    return toks


def evaluate(line):
    try:
        toks = tokenize(line)
    except Syn:
        return "ERROR syntax"

    pos = [0]
    dz = [False]

    def peek():
        if pos[0] < len(toks):
            return toks[pos[0]]
        return None

    def expr():
        v = term()
        while True:
            t = peek()
            if t == '+':
                pos[0] += 1
                r = term()
                v = v + r
            elif t == '-':
                pos[0] += 1
                r = term()
                v = v - r
            else:
                break
        return v

    def term():
        v = unary()
        while True:
            t = peek()
            if t == '*':
                pos[0] += 1
                r = unary()
                v = v * r
            elif t == '/':
                pos[0] += 1
                r = unary()
                if r == 0:
                    dz[0] = True
                    v = 0
                else:
                    q = abs(v) // abs(r)
                    if (v < 0) != (r < 0):
                        q = -q
                    v = q
            elif t == '%':
                pos[0] += 1
                r = unary()
                if r == 0:
                    dz[0] = True
                    v = 0
                else:
                    m = abs(v) % abs(r)
                    if v < 0:
                        m = -m
                    v = m
            else:
                break
        return v

    def unary():
        cnt = 0
        while peek() == '-':
            pos[0] += 1
            cnt += 1
        v = primary()
        if cnt % 2 == 1:
            v = -v
        return v

    def primary():
        t = peek()
        if isinstance(t, tuple):
            pos[0] += 1
            return t[1]
        if t == '(':
            pos[0] += 1
            v = expr()
            if peek() != ')':
                raise Syn()
            pos[0] += 1
            return v
        raise Syn()

    try:
        v = expr()
        if pos[0] != len(toks):
            raise Syn()
    except Syn:
        return "ERROR syntax"
    except RecursionError:
        return "ERROR syntax"

    if dz[0]:
        return "ERROR division by zero"
    return str(v)


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    for line in lines:
        out.append(evaluate(line))
    if out:
        sys.stdout.write("\n".join(out) + "\n")


main()
sys.exit(0)
```