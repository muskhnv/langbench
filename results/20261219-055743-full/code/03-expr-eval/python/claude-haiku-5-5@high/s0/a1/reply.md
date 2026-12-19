This is a recursive-descent parser that tokenizes each line, then evaluates while parsing. Division by zero sets a flag and evaluation continues, so the error is reported only if the line is syntactically valid. Leading zeros are stripped before converting digit strings to `int`, which avoids Python's int-string length limit on long literals. Runs of unary minus are counted iteratively, and the recursion limit is raised for deeply nested parentheses.

```python
import sys


class SyntaxErr(Exception):
    pass


def tokenize(s):
    toks = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == ' ' or c == '\t':
            i += 1
        elif '0' <= c <= '9':
            j = i
            while j < n and '0' <= s[j] <= '9':
                j += 1
            digits = s[i:j].lstrip('0') or '0'
            toks.append(('n', int(digits)))
            i = j
        elif c in '+-*/%()':
            toks.append((c, None))
            i += 1
        else:
            raise SyntaxErr()
    return toks


def evaluate_line(line):
    toks = tokenize(line)
    state = {'pos': 0, 'dz': False}
    L = len(toks)

    def peek():
        p = state['pos']
        return toks[p][0] if p < L else None

    def take():
        p = state['pos']
        state['pos'] = p + 1
        return toks[p]

    def expr():
        v = term()
        while peek() in ('+', '-'):
            op = take()[0]
            r = term()
            if op == '+':
                v = v + r
            else:
                v = v - r
        return v

    def term():
        v = unary()
        while peek() in ('*', '/', '%'):
            op = take()[0]
            r = unary()
            if op == '*':
                v = v * r
            else:
                if r == 0:
                    state['dz'] = True
                    v = 0
                else:
                    q = abs(v) // abs(r)
                    if (v < 0) != (r < 0):
                        q = -q
                    if op == '/':
                        v = q
                    else:
                        v = v - r * q
        return v

    def unary():
        cnt = 0
        while peek() == '-':
            take()
            cnt += 1
        v = primary()
        if cnt % 2 == 1:
            v = -v
        return v

    def primary():
        t = peek()
        if t == 'n':
            return take()[1]
        if t == '(':
            take()
            v = expr()
            if peek() != ')':
                raise SyntaxErr()
            take()
            return v
        raise SyntaxErr()

    v = expr()
    if state['pos'] != L:
        raise SyntaxErr()
    if state['dz']:
        return None
    return v


def main():
    sys.setrecursionlimit(1000000)
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    for line in lines:
        try:
            v = evaluate_line(line)
            if v is None:
                out.append('ERROR division by zero')
            else:
                out.append(str(v))
        except SyntaxErr:
            out.append('ERROR syntax')
    if out:
        sys.stdout.write('\n'.join(out) + '\n')
    sys.exit(0)


main()
```