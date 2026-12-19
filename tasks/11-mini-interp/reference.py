"""Reference interpreter for Mini: tokenizer, recursive-descent parser with the
static checks, and a tree-walking evaluator."""

import sys
import threading

sys.setrecursionlimit(1_000_000)

INT_MIN, INT_MAX = -(1 << 63), (1 << 63) - 1
MAX_CALLS = 1000
KEYWORDS = {"fn", "let", "if", "else", "while", "break", "continue", "return", "print", "array", "len"}
OPS2 = {"==", "!=", "<=", ">=", "&&", "||"}
OPS1 = set("+-*/%<>=!()[]{},;")
DIGITS = set("0123456789")
LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")


class SyntaxErr(Exception):
    def __init__(self, line):
        self.line = line


class RtErr(Exception):
    def __init__(self, line, kind):
        self.line, self.kind = line, kind


# ---------------------------------------------------------------- tokenizer
# A token is (kind, value, line); kind is "int", "id", "sym" (keyword or
# operator, value is its text), "bad" (can never appear in a valid program) or "eof".

def tokenize(src: str) -> list:
    toks, i, line, n = [], 0, 1, len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif c in " \t":
            i += 1
        elif c == "#":
            while i < n and src[i] != "\n":
                i += 1
        elif c in DIGITS:
            j = i
            while j < n and src[j] in DIGITS:
                j += 1
            v = int(src[i:j])
            if v > INT_MAX:
                toks.append(("bad", v, line))
                break
            toks.append(("int", v, line))
            i = j
        elif c in LETTERS:
            j = i
            while j < n and (src[j] in LETTERS or src[j] in DIGITS):
                j += 1
            word = src[i:j]
            toks.append(("sym" if word in KEYWORDS else "id", word, line))
            i = j
        elif src[i:i + 2] in OPS2:
            toks.append(("sym", src[i:i + 2], line))
            i += 2
        elif c in OPS1:
            toks.append(("sym", c, line))
            i += 1
        else:
            toks.append(("bad", c, line))
            break
    toks.append(("eof", None, toks[-1][2] if toks else 1))
    return toks


# ---------------------------------------------------------------- parser

class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0
        self.funcs = {}       # name -> (params, body)
        self.in_fn = False
        self.loops = 0        # enclosing while loops (inside the current function or top level)
        self.scopes = []      # names declared so far in each enclosing block

    # helpers
    def peek(self):
        return self.t[self.i]

    def at(self, text):
        k, v, _ = self.t[self.i]
        return k == "sym" and v == text

    def fail(self):
        raise SyntaxErr(self.t[self.i][2])

    def expect(self, text):
        if not self.at(text):
            self.fail()
        tok = self.t[self.i]
        self.i += 1
        return tok

    def ident(self):
        tok = self.t[self.i]
        if tok[0] != "id":
            self.fail()
        self.i += 1
        return tok

    # program structure
    def program(self):
        self.scopes = [set()]
        body = []
        while self.peek()[0] != "eof":
            if self.at("fn"):
                self.funcdef()
            else:
                body.append(self.statement())
        return body

    def funcdef(self):
        self.expect("fn")
        name = self.ident()
        if name[1] in self.funcs:
            raise SyntaxErr(name[2])
        self.funcs[name[1]] = None
        self.expect("(")
        params = []
        if not self.at(")"):
            while True:
                p = self.ident()
                if p[1] in params:
                    raise SyntaxErr(p[2])
                params.append(p[1])
                if not self.at(","):
                    break
                self.i += 1
        self.expect(")")
        saved = self.in_fn, self.loops, self.scopes
        self.in_fn, self.loops, self.scopes = True, 0, []
        body = self.block(set(params))
        self.in_fn, self.loops, self.scopes = saved
        self.funcs[name[1]] = (params, body)

    def block(self, scope=None):
        self.expect("{")
        self.scopes.append(set() if scope is None else scope)
        stmts = []
        while not self.at("}"):
            stmts.append(self.statement())
        self.i += 1
        self.scopes.pop()
        return stmts

    def statement(self):
        kind, val, line = self.peek()
        if kind == "sym":
            if val == "let":
                self.i += 1
                name = self.ident()
                if name[1] in self.scopes[-1]:
                    raise SyntaxErr(name[2])
                self.scopes[-1].add(name[1])
                self.expect("=")
                e = self.expr()
                self.expect(";")
                return ("let", name[1], e)
            if val == "if":
                self.i += 1
                self.expect("(")
                cond = self.expr()
                self.expect(")")
                then = self.block()
                other = None
                if self.at("else"):
                    self.i += 1
                    other = [self.statement()] if self.at("if") else self.block()
                return ("if", cond, then, other, line)
            if val == "while":
                self.i += 1
                self.expect("(")
                cond = self.expr()
                self.expect(")")
                self.loops += 1
                body = self.block()
                self.loops -= 1
                return ("while", cond, body, line)
            if val in ("break", "continue"):
                if self.loops == 0:
                    self.fail()
                self.i += 1
                self.expect(";")
                return (val,)
            if val == "return":
                if not self.in_fn:
                    self.fail()
                self.i += 1
                e = None if self.at(";") else self.expr()
                self.expect(";")
                return ("return", e)
            if val == "print":
                self.i += 1
                e = self.expr()
                self.expect(";")
                return ("print", e)
            if val == "{":
                return ("block", self.block())
        e = self.expr()
        if self.at("="):
            if not is_target(e):
                self.fail()
            eq_line = self.peek()[2]
            self.i += 1
            rhs = self.expr()
            self.expect(";")
            return ("assign", e, rhs, eq_line)
        self.expect(";")
        return ("expr", e)

    # expressions
    def expr(self):
        node = self.and_()
        while self.at("||"):
            line = self.peek()[2]
            self.i += 1
            node = ("or", node, self.and_(), line)
        return node

    def and_(self):
        node = self.eq()
        while self.at("&&"):
            line = self.peek()[2]
            self.i += 1
            node = ("and", node, self.eq(), line)
        return node

    def eq(self):
        node = self.rel()
        if self.at("==") or self.at("!="):
            _, op, line = self.peek()
            self.i += 1
            node = ("bin", op, node, self.rel(), line)
        return node

    def rel(self):
        node = self.add()
        if self.at("<") or self.at("<=") or self.at(">") or self.at(">="):
            _, op, line = self.peek()
            self.i += 1
            node = ("bin", op, node, self.add(), line)
        return node

    def add(self):
        node = self.mul()
        while self.at("+") or self.at("-"):
            _, op, line = self.peek()
            self.i += 1
            node = ("bin", op, node, self.mul(), line)
        return node

    def mul(self):
        node = self.unary()
        while self.at("*") or self.at("/") or self.at("%"):
            _, op, line = self.peek()
            self.i += 1
            node = ("bin", op, node, self.unary(), line)
        return node

    def unary(self):
        if self.at("-") or self.at("!"):
            _, op, line = self.peek()
            self.i += 1
            return ("neg" if op == "-" else "not", self.unary(), line)
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while self.at("["):
            line = self.peek()[2]
            self.i += 1
            idx = self.expr()
            self.expect("]")
            node = ("index", node, idx, line)
        return node

    def args(self, close):
        out = []
        if not self.at(close):
            out.append(self.expr())
            while self.at(","):
                self.i += 1
                out.append(self.expr())
        self.expect(close)
        return out

    def primary(self):
        kind, val, line = self.peek()
        if kind == "int":
            self.i += 1
            return ("int", val)
        if kind == "id":
            self.i += 1
            if self.at("("):
                self.i += 1
                return ("call", val, self.args(")"), line)
            return ("var", val, line)
        if kind == "sym":
            if val in ("array", "len"):
                self.i += 1
                self.expect("(")
                e = self.expr()
                self.expect(")")
                return (val, e, line)
            if val == "(":
                self.i += 1
                e = self.expr()
                self.expect(")")
                return ("paren", e)
            if val == "[":
                self.i += 1
                return ("list", self.args("]"))
        self.fail()


def is_target(e):
    while e[0] == "index":
        e = e[1]
    return e[0] == "var"


# ---------------------------------------------------------------- evaluator

def fmt(v, path):
    if type(v) is int:
        return str(v)
    if id(v) in path:
        return "[...]"
    path.add(id(v))
    s = "[" + ", ".join(fmt(x, path) for x in v) + "]"
    path.discard(id(v))
    return s


def check(v, line):
    if v < INT_MIN or v > INT_MAX:
        raise RtErr(line, "overflow")
    return v


def need_int(v, line):
    if type(v) is not int:
        raise RtErr(line, "type error")
    return v


class Interp:
    def __init__(self, funcs):
        self.funcs = funcs
        self.out = []
        self.calls = 0
        self.retval = 0

    def find(self, env, name, line):
        for scope in reversed(env):
            if name in scope:
                return scope
        raise RtErr(line, "undefined variable")

    def run_block(self, stmts, env):
        env.append({})
        r = self.run_stmts(stmts, env)
        env.pop()
        return r

    def run_stmts(self, stmts, env):
        for s in stmts:
            r = self.run(s, env)
            if r is not None:
                return r
        return None

    def run(self, s, env):
        k = s[0]
        if k == "expr":
            self.eval(s[1], env)
        elif k == "let":
            v = self.eval(s[2], env)
            env[-1][s[1]] = v
        elif k == "assign":
            self.assign(s[1], s[2], env)
        elif k == "print":
            self.out.append(fmt(self.eval(s[1], env), set()) + "\n")
        elif k == "if":
            c = need_int(self.eval(s[1], env), s[4])
            if c != 0:
                return self.run_block(s[2], env)
            if s[3] is not None:
                return self.run_block(s[3], env)
        elif k == "while":
            while need_int(self.eval(s[1], env), s[3]) != 0:
                r = self.run_block(s[2], env)
                if r == "break":
                    break
                if r == "return":
                    return r
        elif k == "block":
            return self.run_block(s[1], env)
        elif k == "return":
            self.retval = 0 if s[1] is None else self.eval(s[1], env)
            return "return"
        else:  # break / continue
            return k
        return None

    def assign(self, target, rhs, env):
        if target[0] == "var":
            scope = self.find(env, target[1], target[2])
            scope[target[1]] = self.eval(rhs, env)
            return
        chain = []
        while target[0] == "index":
            chain.append(target)
            target = target[1]
        chain.reverse()
        cont = self.find(env, target[1], target[2])[target[1]]
        for node in chain[:-1]:
            cont = self.index(cont, self.eval(node[2], env), node[3])
        last = chain[-1]
        i = self.eval(last[2], env)
        v = self.eval(rhs, env)
        if type(cont) is not list or type(i) is not int:
            raise RtErr(last[3], "type error")
        if not 0 <= i < len(cont):
            raise RtErr(last[3], "index out of range")
        cont[i] = v

    def index(self, a, i, line):
        if type(a) is not list or type(i) is not int:
            raise RtErr(line, "type error")
        if not 0 <= i < len(a):
            raise RtErr(line, "index out of range")
        return a[i]

    def eval(self, e, env):
        k = e[0]
        if k == "int":
            return e[1]
        if k == "var":
            return self.find(env, e[1], e[2])[e[1]]
        if k == "bin":
            return self.binary(e[1], self.eval(e[2], env), self.eval(e[3], env), e[4])
        if k == "paren":
            return self.eval(e[1], env)
        if k == "index":
            a = self.eval(e[1], env)
            return self.index(a, self.eval(e[2], env), e[3])
        if k == "and":
            if need_int(self.eval(e[1], env), e[3]) == 0:
                return 0
            return 1 if need_int(self.eval(e[2], env), e[3]) != 0 else 0
        if k == "or":
            if need_int(self.eval(e[1], env), e[3]) != 0:
                return 1
            return 1 if need_int(self.eval(e[2], env), e[3]) != 0 else 0
        if k == "neg":
            return check(-need_int(self.eval(e[1], env), e[2]), e[2])
        if k == "not":
            return 1 if need_int(self.eval(e[1], env), e[2]) == 0 else 0
        if k == "call":
            return self.call(e, env)
        if k == "list":
            return [self.eval(x, env) for x in e[1]]
        if k == "array":
            n = need_int(self.eval(e[1], env), e[2])
            if n < 0:
                raise RtErr(e[2], "negative size")
            return [0] * n
        if k == "len":
            a = self.eval(e[1], env)
            if type(a) is not list:
                raise RtErr(e[2], "type error")
            return len(a)
        raise AssertionError(k)

    def call(self, e, env):
        _, name, args, line = e
        f = self.funcs.get(name)
        if f is None:
            raise RtErr(line, "undefined function")
        params, body = f
        if len(params) != len(args):
            raise RtErr(line, "wrong argument count")
        vals = [self.eval(a, env) for a in args]
        if self.calls >= MAX_CALLS:
            raise RtErr(line, "stack overflow")
        self.calls += 1
        r = self.run_stmts(body, [dict(zip(params, vals))])
        self.calls -= 1
        if r == "return":
            v, self.retval = self.retval, 0
            return v
        return 0

    def binary(self, op, a, b, line):
        if op in ("==", "!="):
            if type(a) is int and type(b) is int:
                same = a == b
            elif type(a) is list and type(b) is list:
                same = a is b
            else:
                raise RtErr(line, "type error")
            return int(same == (op == "=="))
        if type(a) is not int or type(b) is not int:
            raise RtErr(line, "type error")
        if op == "+":
            return check(a + b, line)
        if op == "-":
            return check(a - b, line)
        if op == "*":
            return check(a * b, line)
        if op in ("/", "%"):
            if b == 0:
                raise RtErr(line, "division by zero")
            q = abs(a) // abs(b)
            if (a < 0) != (b < 0):
                q = -q
            if op == "/":
                return check(q, line)
            return a - b * q
        if op == "<":
            return int(a < b)
        if op == "<=":
            return int(a <= b)
        if op == ">":
            return int(a > b)
        return int(a >= b)


def interpret(src: str) -> str:
    p = Parser(tokenize(src))
    try:
        main = p.program()
    except SyntaxErr as err:
        return f"SYNTAX ERROR line {err.line}\n"
    it = Interp(p.funcs)
    try:
        it.run_stmts(main, [{}])
    except RtErr as err:
        return "".join(it.out) + f"RUNTIME ERROR line {err.line}: {err.kind}\n"
    return "".join(it.out)


def solve(data: str) -> str:
    # deep Mini recursion needs a deep Python stack: run in a thread with a big one
    result = []
    old = threading.stack_size(512 << 20)
    try:
        t = threading.Thread(target=lambda: result.append(interpret(data)))
        t.start()
        t.join()
    finally:
        threading.stack_size(old)
    return result[0]


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
