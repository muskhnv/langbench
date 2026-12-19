import sys


class SyntaxErr(Exception):
    pass


DIGITS = set("0123456789")


def eval_line(s):
    n = len(s)
    pos = 0
    zero = False

    def skip():
        nonlocal pos
        while pos < n and (s[pos] == ' ' or s[pos] == '\t'):
            pos += 1

    def expr():
        nonlocal pos
        v = term()
        while True:
            skip()
            if pos < n and (s[pos] == '+' or s[pos] == '-'):
                op = s[pos]
                pos += 1
                r = term()
                if op == '+':
                    v = v + r
                else:
                    v = v - r
            else:
                break
        return v

    def term():
        nonlocal pos, zero
        v = unary()
        while True:
            skip()
            if pos < n and s[pos] in '*/%':
                op = s[pos]
                pos += 1
                r = unary()
                if op == '*':
                    v = v * r
                else:
                    if r == 0:
                        zero = True
                        v = 0
                    else:
                        q = abs(v) // abs(r)
                        if (v < 0) != (r < 0):
                            q = -q
                        if op == '/':
                            v = q
                        else:
                            v = v - q * r
            else:
                break
        return v

    def unary():
        nonlocal pos
        skip()
        if pos < n and s[pos] == '-':
            pos += 1
            return -unary()
        return primary()

    def primary():
        nonlocal pos
        skip()
        if pos < n and s[pos] in DIGITS:
            start = pos
            while pos < n and s[pos] in DIGITS:
                pos += 1
            digits = s[start:pos].lstrip('0') or '0'
            return int(digits)
        if pos < n and s[pos] == '(':
            pos += 1
            v = expr()
            skip()
            if pos < n and s[pos] == ')':
                pos += 1
                return v
            raise SyntaxErr()
        raise SyntaxErr()

    try:
        v = expr()
        skip()
        if pos != n:
            raise SyntaxErr()
    except SyntaxErr:
        return "ERROR syntax"
    if zero:
        return "ERROR division by zero"
    return str(v)


def main():
    sys.setrecursionlimit(100000)
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    for line in lines:
        out.append(eval_line(line))
    if out:
        sys.stdout.write('\n'.join(out) + '\n')


main()
