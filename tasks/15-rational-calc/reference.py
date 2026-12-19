import sys
from math import gcd

sys.setrecursionlimit(10000)
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

FUNCS = {"floor", "ceil", "round", "abs", "num", "den"}
MAX_EXP = 1000
MAX_PLACES = 100


class SyntaxErr(Exception):
    pass


class CalcError(Exception):
    pass


# ---------------------------------------------------------------- rationals
# A value is a tuple (p, q): q > 0 and gcd(p, q) == 1, so 0 is (0, 1).

def make(p: int, q: int) -> tuple:
    if q < 0:
        p, q = -p, -q
    g = gcd(p, q)
    return (p // g, q // g)


def add(a, b):
    return make(a[0] * b[1] + b[0] * a[1], a[1] * b[1])


def sub(a, b):
    return make(a[0] * b[1] - b[0] * a[1], a[1] * b[1])


def mul(a, b):
    return make(a[0] * b[0], a[1] * b[1])


def div(a, b):
    if b[0] == 0:
        raise CalcError("division by zero")
    return make(a[0] * b[1], a[1] * b[0])


def power(a, e):
    if e[1] != 1:
        raise CalcError("non-integer exponent")
    n = e[0]
    if abs(n) > MAX_EXP:
        raise CalcError("exponent too large")
    if n < 0:
        if a[0] == 0:
            raise CalcError("division by zero")
        a, n = make(a[1], a[0]), -n
    return (a[0] ** n, a[1] ** n)


def floor_int(a) -> int:
    return a[0] // a[1]  # Python // rounds toward minus infinity


def ceil_int(a) -> int:
    return -((-a[0]) // a[1])


def round_int(a) -> int:
    """Nearest integer, ties away from zero."""
    p, q = a
    n = (2 * abs(p) + q) // (2 * q)
    return -n if p < 0 else n


def apply_func(name, a):
    if name == "floor":
        return (floor_int(a), 1)
    if name == "ceil":
        return (ceil_int(a), 1)
    if name == "round":
        return (round_int(a), 1)
    if name == "abs":
        return (abs(a[0]), a[1])
    if name == "num":
        return (a[0], 1)
    return (a[1], 1)  # den


def fmt(a) -> str:
    return str(a[0]) if a[1] == 1 else f"{a[0]}/{a[1]}"


def fmt_places(a, k: int) -> str:
    n = round_int(make(a[0] * 10 ** k, a[1]))
    digits = str(abs(n)).rjust(k + 1, "0")
    sign = "-" if n < 0 else ""
    if k == 0:
        return sign + digits
    return sign + digits[:-k] + "." + digits[-k:]


# ---------------------------------------------------------------- parsing

def tokenize(s: str) -> list:
    """Tokens are (kind, text); kind is 'num', 'name' or the operator character."""
    toks, i, n = [], 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t":
            i += 1
        elif "0" <= c <= "9":
            j = i
            while j < n and "0" <= s[j] <= "9":
                j += 1
            if j + 1 < n and s[j] == "." and "0" <= s[j + 1] <= "9":
                j += 1
                while j < n and "0" <= s[j] <= "9":
                    j += 1
            toks.append(("num", s[i:j]))
            i = j
        elif c.isascii() and (c.isalpha() or c == "_"):
            j = i
            while j < n and s[j].isascii() and (s[j].isalnum() or s[j] == "_"):
                j += 1
            toks.append(("name", s[i:j]))
            i = j
        elif c in "+-*/^()=:":
            toks.append((c, c))
            i += 1
        else:
            raise SyntaxErr
    return toks


def literal(text: str) -> tuple:
    whole, _, frac = text.partition(".")
    return make(int(whole + frac), 10 ** len(frac))


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def kind(self, k=0):
        j = self.i + k
        return self.t[j][0] if j < len(self.t) else None

    def take(self):
        if self.i >= len(self.t):
            raise SyntaxErr
        tok = self.t[self.i]
        self.i += 1
        return tok

    def expect(self, kind):
        if self.take()[0] != kind:
            raise SyntaxErr

    def expr(self):
        node = self.term()
        while self.kind() in ("+", "-"):
            node = ("bin", self.take()[0], node, self.term())
        return node

    def term(self):
        node = self.factor()
        while self.kind() in ("*", "/"):
            node = ("bin", self.take()[0], node, self.factor())
        return node

    def factor(self):
        if self.kind() == "-":
            self.take()
            return ("neg", self.factor())
        return self.power()

    def power(self):
        base = self.atom()
        if self.kind() == "^":
            self.take()
            return ("pow", base, self.factor())
        return base

    def atom(self):
        kind, text = self.take()
        if kind == "num":
            return ("lit", literal(text))
        if kind == "name":
            if text in FUNCS:
                self.expect("(")
                arg = self.expr()
                self.expect(")")
                return ("call", text, arg)
            return ("var", text)
        if kind == "(":
            node = self.expr()
            self.expect(")")
            return node
        raise SyntaxErr


def parse_statement(toks):
    """Returns (target name or None, tree, places or None)."""
    p = Parser(toks)
    target = places = None
    if p.kind() == "name" and toks[0][1] not in FUNCS and p.kind(1) == "=":
        target = toks[0][1]
        p.i = 2
    tree = p.expr()
    if target is None and p.kind() == ":":
        p.take()
        kind, text = p.take()
        if kind != "num" or "." in text or int(text) > MAX_PLACES:
            raise SyntaxErr
        places = int(text)
    if p.i != len(toks):
        raise SyntaxErr
    return target, tree, places


# ---------------------------------------------------------------- evaluation

def ev(node, env):
    """Left to right, depth first; the first error stops the evaluation."""
    t = node[0]
    if t == "lit":
        return node[1]
    if t == "var":
        if node[1] not in env:
            raise CalcError("undefined variable " + node[1])
        return env[node[1]]
    if t == "neg":
        v = ev(node[1], env)
        return (-v[0], v[1])
    if t == "call":
        return apply_func(node[1], ev(node[2], env))
    if t == "pow":
        base = ev(node[1], env)
        return power(base, ev(node[2], env))
    op = node[1]
    a = ev(node[2], env)
    b = ev(node[3], env)
    if op == "+":
        return add(a, b)
    if op == "-":
        return sub(a, b)
    if op == "*":
        return mul(a, b)
    return div(a, b)


def run_line(line: str, env: dict):
    try:
        toks = tokenize(line)
        if not toks:
            return None
        target, tree, places = parse_statement(toks)
    except SyntaxErr:
        return "ERROR syntax"
    try:
        v = ev(tree, env)
    except CalcError as e:
        return "ERROR " + str(e)
    if target is not None:
        env[target] = v
    return fmt(v) if places is None else fmt_places(v, places)


def solve(data: str) -> str:
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    env, out = {}, []
    for line in lines:
        res = run_line(line, env)
        if res is not None:
            out.append(res + "\n")
    return "".join(out)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
