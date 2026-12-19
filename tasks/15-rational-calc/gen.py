import importlib.util
import random
from fractions import Fraction
from pathlib import Path

_spec = importlib.util.spec_from_file_location("rc_ref", Path(__file__).with_name("reference.py"))
ref = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ref)

LIMIT = 1000  # max digits of a reduced numerator / denominator (statement guarantee)


# ------------------------------------------------------------------ guarantee checker
# Independent of the reference evaluator: evaluates *every* subexpression (also the
# ones after an error) and rejects a line if any value is over the limit.

class TooBig(Exception):
    pass


def digits(n: int) -> int:
    n = abs(n)
    if n.bit_length() < 3300:
        return len(str(n))
    if n.bit_length() > 3400:
        return LIMIT + 1
    return len(str(n))


def check(v):
    if v is not None and (digits(v.numerator) > LIMIT or digits(v.denominator) > LIMIT):
        raise TooBig
    return v


def full(node, env):
    t = node[0]
    if t == "lit":
        return check(Fraction(*node[1]))
    if t == "var":
        return env.get(node[1])
    if t == "neg":
        v = full(node[1], env)
        return None if v is None else -v
    if t == "call":
        v = full(node[2], env)
        if v is None:
            return None
        f = node[1]
        if f == "floor":
            return Fraction(v.numerator // v.denominator)
        if f == "ceil":
            return Fraction(-((-v.numerator) // v.denominator))
        if f == "round":
            n = (2 * abs(v.numerator) + v.denominator) // (2 * v.denominator)
            return Fraction(-n if v < 0 else n)
        if f == "abs":
            return abs(v)
        if f == "num":
            return Fraction(v.numerator)
        return Fraction(v.denominator)
    if t == "pow":
        a, e = full(node[1], env), full(node[2], env)
        if a is None or e is None or e.denominator != 1 or abs(e) > 1000 or (a == 0 and e < 0):
            return None
        d = max(digits(a.numerator), digits(a.denominator))
        if abs(int(e)) * (d - 1) + 1 > LIMIT:
            raise TooBig
        return check(a ** int(e))
    a, b = full(node[2], env), full(node[3], env)
    if a is None or b is None:
        return None
    op = node[1]
    if op == "+":
        return check(a + b)
    if op == "-":
        return check(a - b)
    if op == "*":
        return check(a * b)
    return None if b == 0 else check(a / b)


class Session:
    """Builds one test input line by line, keeping the variable environment in sync."""

    def __init__(self):
        self.lines = []
        self.env = {}      # reference environment (tuples)
        self.fenv = {}     # Fraction environment for the checker

    def try_add(self, line: str) -> bool:
        try:
            toks = ref.tokenize(line)
            if toks:
                target, tree, _ = ref.parse_statement(toks)
                try:
                    v = full(tree, self.fenv)
                except TooBig:
                    return False
                if target is not None and v is not None:
                    self.fenv[target] = v
        except ref.SyntaxErr:
            pass
        ref.run_line(line, self.env)
        self.lines.append(line)
        return True

    def add(self, line: str):
        if not self.try_add(line):
            raise ValueError("line breaks the size guarantee: " + line[:80])

    def text(self) -> str:
        return "".join(ln + "\n" for ln in self.lines)


def script(lines) -> str:
    s = Session()
    for ln in lines:
        s.add(ln)
    return s.text()


# ------------------------------------------------------------------ handwritten cases

BASICS = [
    "1 + 2", "7", "0", "007", "1 - 1", "2 - 3 * 4", "(2 - 3) * 4", "8 - 3 - 2", "8 / 4 / 2", "2 * 3 / 4",
    "1 / 3", "6 / 4", "-6 / 4", "6 / -4", "-6 / -4", "6/-4", "0 / 5", "0 / -5", "-0", "- 0 / 7", "0 * -3",
    "1/3 + 1/6", "1/2 - 1/2", "1/2 - 2/3", "-1/2 - -1/2", "10 / 5", "100 / 8 * 2", "3 * (1/3)",
    "1.25", "-1.25", "0.1 + 0.2", "0.1 * 3", "1 / 0.1", "007.500", "3.0", "-0.0", "0.000", "10.10",
    "0.001 - 0.0005", "123456789.123456789", "1 - 0.9999999999999999999999",
    "1--1", "1 - - 1", "--5", "- - -5", "-(-(-(1)))", "2*-3", "-2*-3", "-(2-5)", "1 -2", "\t3\t*\t4\t",
    "  2+2  ", "((((((((5))))))))", "2 * (3 + 4) * 5", "1/2/3/4", "1/(2/(3/4))",
]

POWERS = [
    "2^10", "2 ^ 0", "2^3^2", "(2^3)^2", "2^2^3", "-2^2", "(-2)^2", "(-2)^3", "-2^3", "- 2 ^ 2 ^ 2",
    "2^-3", "2^-1", "2^ -2", "2^-2^2", "2^-1^2", "2^--2", "2^---2", "-2^-2", "(-2)^-3", "(2/3)^-2",
    "(-2/3)^-3", "(-3/4)^2", "(1/2)^0", "0^0", "0^5", "0^1000", "0^-1", "0^-1000", "(0/7)^-2", "1^1000",
    "(-1)^1000", "(-1)^999", "(-1)^-999", "2^1000", "2^-1000", "2^1001", "2^-1001", "0^1001", "0^-1001",
    "1^1001", "(-1)^-1001", "2^(1/2)", "2^0.5", "2^1.0", "4^(6/3)", "4^(3/2)", "2^(3-3)", "2^(2^3)",
    "(1/0)^0.5", "2^0.5 + 1/0", "1/0 + 2^0.5", "2^(1/0)", "0^(1/2)", "0^-0.5", "(-8)^(1/3)",
    "2^(10^4)", "2^(-10^4)", "0^(-10^4)", "1^(1/2)", "1^10000", "2^1000.0", "(1/2)^-1000", "(10/3)^-7",
    "2^(1000/1)", "2^(2001/2)",
]

FUNCS = [
    "floor(7/2)", "floor(-7/2)", "floor(-3)", "floor(3)", "floor(0)", "floor(-1/1000)", "floor(1/1000)",
    "ceil(7/2)", "ceil(-7/2)", "ceil(3)", "ceil(-3)", "ceil(0)", "ceil(-1/1000)", "ceil(1/1000)",
    "round(5/2)", "round(-5/2)", "round(3/2)", "round(-3/2)", "round(1/2)", "round(-1/2)", "round(7/2)",
    "round(-7/2)", "round(0)", "round(-7/3)", "round(-8/3)", "round(7/3)", "round(8/3)", "round(2.5)",
    "round(-2.5)", "round(-2.4999)", "round(-2.5001)", "round(9/2) - round(-9/2)", "round(-1/3)",
    "abs(-3/4)", "abs(3/4)", "abs(0)", "abs(-5)", "-abs(-5)", "num(-6/4)", "den(-6/4)", "num(6/4)",
    "den(5)", "num(0)", "den(0)", "num(-7)", "den(0.125)", "num(0.125)", "den(1/3 + 1/6)",
    "floor(-floor(-7/2)/3)", "ceil(ceil(5/2)/2)", "abs(floor(-1/2))", "floor(2^-1) + ceil(2^-1)",
    "floor (7/2)", "abs\t(-1)", "round(round(5/2)/2)", "floor(-10^30/7)", "ceil(-10^30/7)",
    "round(-10^30/4 - 1/2)", "round(10^30/4 + 1/2)", "floor(-(2^70+1)/2)", "den(-(2^70)/6)",
]

DISPLAY = [
    "1/3 : 5", "2/3 : 0", "-2/3 : 0", "-1/3 : 0", "1/2 : 0", "-1/2 : 0", "3/2 : 0", "-3/2 : 0",
    "1/8 : 2", "-1/8 : 2", "1/8 : 1", "-1/8 : 1", "-2/3 : 3", "-1/1000 : 2", "-1/1000 : 3", "-1/2000 : 3",
    "1/2000 : 3", "-0.0049 : 2", "-0.005 : 2", "-0.0051 : 2", "0.995 : 2", "-0.995 : 2", "9.9999 : 3",
    "-9.9999 : 3", "5 : 2", "-5 : 0", "0 : 4", "0 : 0", "-7 : 3", "22/7 : 100", "-22/7 : 50",
    "1/3:5", "1/3 : 007", "1/3 : 00", "2^-20 : 10", "-2^-20 : 10", "2^-20 : 6", "-2^-20 : 6",
    "10^40/3 : 2", "-10^40/3 : 2", "123456789/1000 : 1", "-123456789/1000 : 2", "1/7 : 100",
    "1/0 : 3", "nothing : 2", "2^0.5 : 1",
    "1/3 : 101", "1/3 : 1000", "1/3 : 1.5", "1/3 : 2.0", "1/3 : -1", "1/3 :", ": 2", "1/3 : 2 : 2",
    "1/3 : x", "1/3 : (2)", "1/3 : 2 + 1",
]

VARIABLES = [
    "x = 5", "x", "y = x^2", "y", "x = x + 1", "x", "y", "X", "z = 1/0", "z", "x = 1/0", "x",
    "x = undefinedvar", "x", "w = w", "w", "_a1 = 2/3", "_a1 * 3", "a_b_C9 = _a1 ^ -2", "a_b_C9",
    "Floor = 7", "Floor", "floor(Floor/2)", "rounds = 1", "rounds + 1", "abs1 = -1", "abs(abs1)",
    "big = 2^200", "big = big * big", "big", "big = big / 2^400", "big", "neg = -1/3", "neg^2", "-neg",
    "neg : 3", "x=y", "x", "x =x*x", "q = q + 1", "q", "r = 2^0.5", "r", "x = 2^1001", "x",
    "longName_With_Digits_123 = 1/7", "longName_With_Digits_123 * 7",
]

ERRORS = [
    "1/0 + q", "q + 1/0", "q + r", "1/0 + 2^1001", "2^1001 + 1/0", "2^0.5 + 2^1001", "2^1001 * 2^0.5",
    "(1/0)^0.5", "2^(1/0)", "0^-1 + q", "q^(1/0)", "floor(1/0) + q", "abs(q) + 1/0", "1/(1-1) * qq",
    "qq * 1/(1-1)", "1/0 / q", "2^(0.5 + q)", "(q)^1001", "2^1001^0", "2^0^1001", "0^-2^0.5",
    "0^(-1) + 2^0.5", "-1/0", "- q", "1/(0^1)", "x0 = 3", "x0 / (x0 - 3)", "(x0 - 3)^-1", "x0^(x0/2)",
    "x0^(x0*400)", "x0^(-x0*400)", "x0^(-x0*333)", "1/q : 2",
]

SYNTAX = [
    "1.", ".5", "1..2", "1.2.3", "1 .5", "()", "2(3)", "(2)(3)", "2 (3)", "+5", "5 +", "* 2", "2 ** 3",
    "2 ^", "^2", "2 ^ ^ 3", "2x", "x y", "1 2", "3 x", "#", "1,5", "1 % 2", "2!", "x =", "=", "= 3",
    "x = y = 3", "(x) = 3", "1 = x", "x == 1", "-x = 3", "x = 1 : 2", "floor = 3", "floor", "floor + 1",
    "floor()", "floor(1, 2)", "floor 1", "foo(3)", "Floor(3)", "ROUND(1/2)", "(1", "1)", "((1)", "(1))",
    ")(", "1 / 0 +", "1/0)", "q )", "2^1001 *", "abs(-1", "num()", "x = ", "1 + + 2", "1 * / 2", "2 - * 3",
    "1/3 : ", "1e3", "0x10", "1_000", "$x", "x.y", "x = 1.", "- ", "-", "3 -", "(((((2))))", "2 ^-",
]

BLANKS = "\n   \n\t\n1\n\n \t \n-1\n\n"

BOUNDARY = [
    "2^31", "2^31 - 1", "-2^31", "2^32", "2^63", "2^63 - 1", "-2^63", "-2^63 - 1", "2^64", "2^64 - 1",
    "9223372036854775807 + 1", "-9223372036854775808 - 1", "18446744073709551615 + 1",
    "4294967296 * 4294967296", "3037000500 * 3037000500", "2^64 * 2^64", "2^127", "2^128", "2^128 - 1",
    "-2^127 - 1", "2^127 * 2", "1/2^64", "1/(2^64 + 1)", "(2^64 + 1) / (2^65 + 2)", "(2^100 * 3) / (2^100 * 5)",
    "(3^50 * 7) / (3^48 * 14)", "1/3 + 1/2^70", "1/(2^61 - 1) + 1/(2^89 - 1)", "(2^89 - 1)/(2^61 - 1)",
    "123456789012345678901234567890 * 987654321098765432109876543210",
    "123456789012345678901234567890 / 987654321098765432109876543210",
    "100000000000000000000000000000000000000000000000000000000000 - 1",
    "0.00000000000000000000000000000000000000000000000000000000001",
    "99999999999999999999999999999.9999999999999999999999999999999 + 0.0000000000000000000000000000001",
    "(2^64)^-1 : 30", "2^64 : 3", "floor(2^65/3)", "ceil(-2^65/3)", "round(2^65/3)", "round(-(2^65+1)/2)",
    "num((2^64 - 1)/(2^32 - 1))", "den(2^64/(2^66 - 4))", "abs(-2^100)", "10^18 * 10^18", "10^19 / 10^37",
    "(10^20 + 1)^3", "(1 - 10^20)^3", "1000000007^4 / 998244353^4", "(2/3)^200 * (3/2)^199",
]


# ------------------------------------------------------------------ random expressions

VARS = ["a", "b", "c", "x", "y", "z", "foo", "Bar", "_t", "v1"]
UNDEF = ["q", "X", "zz", "A"]


def sp(r):
    return r.choice(["", "", "", " ", " ", "  ", "\t"])


def number(r: random.Random, big: bool) -> str:
    k = r.random()
    if k < 0.45:
        return str(r.choice([0, 1, 1, 2, 2, 3, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 16, 25, 100]))
    if k < 0.65:
        return str(r.randint(0, 10 ** r.randint(2, 6)))
    if k < 0.85:
        w = str(r.randint(0, 99)) if r.random() < 0.8 else "00" + str(r.randint(0, 9))
        return w + "." + "".join(r.choice("0123456789") for _ in range(r.randint(1, 4)))
    if big:
        n = r.randint(15, 45)
        s = str(r.randint(1, 9)) + "".join(r.choice("0123456789") for _ in range(n - 1))
        if r.random() < 0.3:
            cut = r.randint(1, n - 1)
            s = s[:cut] + "." + s[cut:]
        return s
    return str(r.randint(0, 50))


def exponent(r: random.Random, depth: int, big: bool) -> str:
    k = r.random()
    if k < 0.75:
        e = str(r.randint(0, 12 if big else 5))
        return ("-" + sp(r) + e) if r.random() < 0.35 else e
    if k < 0.82:
        return r.choice(["(1/2)", "0.5", "(4/2)", "2.0", "(-6/3)", "(1/3)", "-0.5", "(9/3)"])
    if k < 0.86:
        return r.choice(["1001", "-1001", "(10^4)", "2000", "-(1000+1)", "1000", "-1000"])
    if k < 0.9:
        return r.choice(VARS)
    return "(" + sp(r) + term(r, 0, False) + sp(r) + ")" if r.random() < 0.5 else "-" + exponent(r, depth, big)


def atom(r: random.Random, depth: int, big: bool) -> str:
    k = r.random()
    if depth <= 0 or k < 0.4:
        return number(r, big)
    if k < 0.62:
        return r.choice(VARS) if r.random() < 0.93 else r.choice(UNDEF)
    if k < 0.78:
        f = r.choice(["floor", "ceil", "round", "round", "abs", "num", "den"])
        return f + sp(r) + "(" + sp(r) + expr(r, depth - 1, big) + sp(r) + ")"
    return "(" + sp(r) + expr(r, depth - 1, big) + sp(r) + ")"


def power(r, depth, big):
    a = atom(r, depth, big)
    if r.random() < 0.18:
        return a + sp(r) + "^" + sp(r) + exponent(r, depth, big)
    return a


def factor(r, depth, big):
    if r.random() < 0.15:
        return "-" + sp(r) + factor(r, depth - 1, big)
    return power(r, depth, big)


def term(r, depth, big):
    s = factor(r, depth, big)
    for _ in range(r.choice([0, 0, 0, 1, 1, 2])):
        s += sp(r) + r.choice("**//") + sp(r) + factor(r, depth, big)
    return s


def expr(r, depth, big):
    s = term(r, depth, big)
    for _ in range(r.choice([0, 1, 1, 2])):
        s += sp(r) + r.choice("+-") + sp(r) + term(r, depth, big)
    return s


def mutate(r: random.Random, s: str) -> str:
    i = r.randrange(len(s) + 1)
    k = r.random()
    if k < 0.4:
        return s[:i] + r.choice(["(", ")", "+", "*", "/", "^", " 1", "x ", "=", ":", "--", "."]) + s[i:]
    if k < 0.75 and s:
        return s[:i] + s[i + 1:]
    return s[:i] + r.choice([".", "#", ",", "%", "()", "floor", "1.", " :2"]) + s[i:]


def random_script(r: random.Random, n: int, depth: int, big: bool) -> str:
    s = Session()
    for v in VARS:
        s.add(f"{v} = {number(r, big)}" if r.random() < 0.7 else f"{v}={number(r, big)}/{r.randint(1, 30)}")
    while len(s.lines) < n:
        k = r.random()
        e = sp(r) + expr(r, depth, big) + sp(r)
        if k < 0.3:
            line = sp(r) + r.choice(VARS) + sp(r) + "=" + e
        elif k < 0.75:
            line = e
        elif k < 0.87:
            line = e + ":" + sp(r) + str(r.choice([0, 0, 1, 2, 3, 5, 10, 20]))
        elif k < 0.98:
            line = mutate(r, e)
            try:
                if ref.tokenize(line):
                    ref.parse_statement(ref.tokenize(line))
                    continue  # mutation still parses: skip, keep the syntax-error share honest
            except ref.SyntaxErr:
                pass
        else:
            line = r.choice(["", " ", "\t"])
        try:
            if len(ref.tokenize(line)) > 200:
                continue
        except ref.SyntaxErr:
            pass
        if len(line) > 1000:
            continue
        s.try_add(line)
    return s.text()


# ------------------------------------------------------------------ big-number scripts

def newton_sqrt(s: "Session", n: int):
    """Newton steps for sqrt(n) while the iterate stays within the limit (digits double each step)."""
    s.add(f"r = {n}" if n < 4 else f"r = {n}/2")
    while s.try_add("r = r/2 + " + str(n) + "/(2*r)"):
        pass
    for line in ["r : 100", "-r : 100", "floor(r * 10^50)", "den(r) : 3", "(r - 1/r) : 30", "r * r - " + str(n)]:
        s.try_add(line)  # the last one is over the limit after the final step, so it is skipped


def harmonic(n: int) -> list[str]:
    out = ["h = 0", "s = 0"]
    for k in range(1, n + 1):
        out.append(f"h = h + 1/{k}")
        if k % 3 == 0:
            out.append(f"s = s - 1/{k}^2" if k % 2 else f"s = s + 1/{k}^2")
    out += ["h : 50", "s : 50", "round(h)", "floor(-h)", "num(h) - den(h)"]
    return out


def bernoulli(m: int) -> list[str]:
    """Akiyama-Tanigawa: b0 holds B_n after round n."""
    out = []
    for n in range(m + 1):
        out.append(f"a{n} = 1/{n + 1}")
        for j in range(n, 0, -1):
            out.append(f"a{j - 1} = {j} * (a{j - 1} - a{j})")
        out.append("a0")
    out += ["a0 : 20", "-a0 : 20", "round(a0)", "num(a0)", "den(a0)"]
    return out


def big_mix(r: random.Random, n: int) -> str:
    s = Session()
    s.add("p = 3^1000 / 7^500")
    s.add("m = (2/3)^-999")
    s.add("k = (-5)^777 / 11^333")
    names = ["p", "m", "k"]
    s.add(f"u = {number(r, True)}^{r.randint(30, 80)} / {number(r, True)}^{r.randint(20, 60)}")
    names.append("u")
    while len(s.lines) < n:
        a, b = r.choice(names), r.choice(names)
        k = r.random()
        if k < 0.25:
            line = f"{a} + {b}"
        elif k < 0.4:
            line = f"{a} * {b} - {b}"
        elif k < 0.55:
            line = f"t{r.randint(0, 9)} = {a} / ({b} - {r.randint(-9, 9)})"
        elif k < 0.65:
            line = f"{a} = {a} * {r.randint(-100, 100)}/{r.randint(1, 99)} + {b} / {r.randint(1, 10 ** 6)}"
        elif k < 0.72:
            line = f"{a} : {r.choice([0, 1, 10, 40, 100])}"
        elif k < 0.8:
            line = f"{r.choice(['floor', 'ceil', 'round'])}({a} / {b})"
        elif k < 0.88:
            line = f"num({a}) - den({b})^2"
        elif k < 0.94:
            line = f"{a} = ({number(r, True)})^{r.randint(-60, 60)} - {b}"
        else:
            line = f"({a} - {b}) / ({b} - {a})"
        if s.try_add(line):
            target = ref.parse_statement(ref.tokenize(line))[0]
            if target is not None and target in s.env and target not in names:
                names.append(target)
    return s.text()


def cases() -> list[str]:
    r = random.Random(1515)
    cs = [
        script(BASICS),
        script(POWERS),
        script(FUNCS),
        script(DISPLAY),
        script(VARIABLES),
        script(ERRORS),
        script(SYNTAX),
        BLANKS,
        script(BOUNDARY),
    ]
    for n, depth, big in [(60, 2, False), (150, 3, False), (300, 3, True), (1000, 4, False), (1500, 4, True)]:
        cs.append(random_script(r, n, depth, big))
    s = Session()
    for n in (2, 3, 10, 9999):
        newton_sqrt(s, n)
    cs.append(s.text())
    cs.append(script(bernoulli(60)))
    cs.append(script(harmonic(1000)))
    cs.append(big_mix(r, 300))
    cs.append(big_mix(r, 500))
    return cs
