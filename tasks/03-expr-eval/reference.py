import sys

sys.setrecursionlimit(20000)


class SyntaxErr(Exception):
    pass


class DivZero(Exception):
    pass


def tokenize(s: str) -> list:
    toks, i = [], 0
    while i < len(s):
        c = s[i]
        if c in " \t":
            i += 1
        elif c.isdigit() and c.isascii():
            j = i
            while j < len(s) and s[j].isdigit() and s[j].isascii():
                j += 1
            toks.append(int(s[i:j]))
            i = j
        elif c in "+-*/%()":
            toks.append(c)
            i += 1
        else:
            raise SyntaxErr
    return toks


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expr(self):
        node = self.term()
        while self.peek() in ("+", "-"):
            node = (self.take(), node, self.term())
        return node

    def term(self):
        node = self.unary()
        while self.peek() in ("*", "/", "%"):
            node = (self.take(), node, self.unary())
        return node

    def unary(self):
        if self.peek() == "-":
            self.take()
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        tok = self.take()
        if isinstance(tok, int):
            return tok
        if tok == "(":
            node = self.expr()
            if self.take() != ")":
                raise SyntaxErr
            return node
        raise SyntaxErr


def ev(node):
    """Evaluate everything; remember whether any divisor was zero."""
    if isinstance(node, int):
        return node, False
    if node[0] == "neg":
        v, z = ev(node[1])
        return -v, z
    op, a, b = node
    x, za = ev(a)
    y, zb = ev(b)
    z = za or zb
    if op == "+":
        return x + y, z
    if op == "-":
        return x - y, z
    if op == "*":
        return x * y, z
    if y == 0:
        return 0, True
    q = abs(x) // abs(y)
    if (x < 0) != (y < 0):
        q = -q
    return (q if op == "/" else x - y * q), z


def evaluate(line: str) -> str:
    try:
        toks = tokenize(line)
        p = Parser(toks)
        tree = p.expr()
        if p.i != len(toks):
            raise SyntaxErr
    except SyntaxErr:
        return "ERROR syntax"
    v, z = ev(tree)
    return "ERROR division by zero" if z else str(v)


def solve(data: str) -> str:
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return "".join(evaluate(ln) + "\n" for ln in lines)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
