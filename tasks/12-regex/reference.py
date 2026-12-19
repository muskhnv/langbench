"""Reference: full-match regular expressions via a Thompson NFA simulated as a set of states.

Parse the pattern into a tree, expand bounded repetition into copies, compile to an NFA
with character states and epsilon states, then track the set of live character states
(a bitmask) across the subject. O(size * length) per subject, no backtracking.
"""

from __future__ import annotations

import sys

ALL = frozenset(chr(c) for c in range(32, 127))  # printable ASCII, the only characters in subjects
ESCAPABLE = frozenset("\\.[]()|*+?{}^-")
MAX_COUNT = 100


class Invalid(Exception):
    pass


# Tree nodes: ("set", chars) | ("cat", [nodes]) | ("alt", [nodes]) | ("rep", node, lo, hi or None)
class Parser:
    def __init__(self, p: str):
        self.p = p
        self.i = 0

    def peek(self) -> str | None:
        return self.p[self.i] if self.i < len(self.p) else None

    def parse(self):
        node = self.alt()
        if self.i != len(self.p):  # only an unmatched ")" stops alt() early
            raise Invalid
        return node

    def alt(self):
        branches = [self.branch()]
        while self.peek() == "|":
            self.i += 1
            branches.append(self.branch())
        return ("alt", branches)

    def branch(self):
        items = []
        while self.peek() is not None and self.peek() not in "|)":
            items.append(self.piece())
        return ("cat", items)

    def piece(self):
        node = self.atom()
        while self.peek() is not None and self.peek() in "*+?{":
            node = self.quant(node)
        return node

    def atom(self):
        c = self.peek()
        if c in "*+?{":
            raise Invalid  # nothing to repeat
        if c in "]}":
            raise Invalid  # unescaped closer
        self.i += 1
        if c == "(":
            node = self.alt()
            if self.peek() != ")":
                raise Invalid
            self.i += 1
            return node
        if c == ".":
            return ("set", ALL)
        if c == "[":
            return self.char_class()
        if c == "\\":
            return ("set", frozenset(self.escape()))
        return ("set", frozenset(c))

    def escape(self) -> str:
        c = self.peek()
        if c is None or c not in ESCAPABLE:
            raise Invalid
        self.i += 1
        return c

    def class_char(self) -> str:
        c = self.p[self.i]
        self.i += 1
        if c == "\\":
            return self.escape()
        return c

    def char_class(self):
        negated = self.peek() == "^"
        if negated:
            self.i += 1
        chars: set[str] = set()
        items = 0
        while True:
            c = self.peek()
            if c is None:
                raise Invalid  # unterminated class
            if c == "]":
                self.i += 1
                break
            lo = self.class_char()
            if self.peek() == "-" and self.i + 1 < len(self.p) and self.p[self.i + 1] != "]":
                self.i += 1
                hi = self.class_char()
                if ord(lo) > ord(hi):
                    raise Invalid
                chars.update(chr(x) for x in range(ord(lo), ord(hi) + 1))
            else:
                chars.add(lo)
            items += 1
        if items == 0:
            raise Invalid  # empty class
        return ("set", ALL - chars if negated else frozenset(chars))

    def quant(self, node):
        c = self.p[self.i]
        self.i += 1
        if c == "*":
            return ("rep", node, 0, None)
        if c == "+":
            return ("rep", node, 1, None)
        if c == "?":
            return ("rep", node, 0, 1)
        lo = self.number()
        hi = lo
        if self.peek() == ",":
            self.i += 1
            hi = None if self.peek() == "}" else self.number()
        if self.peek() != "}":
            raise Invalid
        self.i += 1
        if hi is not None and lo > hi:
            raise Invalid
        return ("rep", node, lo, hi)

    def number(self) -> int:
        j = self.i
        while self.i < len(self.p) and self.p[self.i] in "0123456789":
            self.i += 1
        if j == self.i:
            raise Invalid
        v = int(self.p[j:self.i])
        if v > MAX_COUNT:
            raise Invalid
        return v


class NFA:
    """State k is either ("char", chars, next) or ("eps", [nexts]) or ("match",)."""

    def __init__(self):
        self.states: list = []

    def add(self, st) -> int:
        self.states.append(st)
        return len(self.states) - 1

    def compile(self, node, nxt: int) -> int:
        """Build states that match `node` and then continue at `nxt`; return the entry state."""
        kind = node[0]
        if kind == "set":
            return self.add(("char", node[1], nxt))
        if kind == "cat":
            for item in reversed(node[1]):
                nxt = self.compile(item, nxt)
            return nxt
        if kind == "alt":
            if len(node[1]) == 1:
                return self.compile(node[1][0], nxt)
            return self.add(("eps", [self.compile(b, nxt) for b in node[1]]))
        _, sub, lo, hi = node
        if hi is None:  # X{lo,} = lo copies of X, then X*
            loop = self.add(("eps", []))
            self.states[loop][1].extend([self.compile(sub, loop), nxt])
            s = loop
        else:  # X{lo,hi} = lo copies of X, then hi-lo copies of X?
            s = nxt
            for _ in range(hi - lo):
                s = self.add(("eps", [self.compile(sub, s), s]))
        for _ in range(lo):
            s = self.compile(sub, s)
        return s


class Matcher:
    def __init__(self, tree):
        nfa = NFA()
        match = nfa.add(("match",))
        start = nfa.compile(tree, match)
        self.states = nfa.states
        self.match_bit = 1 << match
        self.start = self.closure(start)
        # after[s]: live set reached by consuming a character in char state s
        self.after = {k: self.closure(st[2]) for k, st in enumerate(self.states) if st[0] == "char"}
        self.by_char = {}
        for ch in ALL:
            m = 0
            for k, st in enumerate(self.states):
                if st[0] == "char" and ch in st[1]:
                    m |= 1 << k
            self.by_char[ch] = m

    def closure(self, s: int) -> int:
        """Bitmask of char/match states reachable from s through epsilon states only."""
        seen = {s}
        stack = [s]
        out = 0
        while stack:
            k = stack.pop()
            st = self.states[k]
            if st[0] == "eps":
                for t in st[1]:
                    if t not in seen:
                        seen.add(t)
                        stack.append(t)
            else:
                out |= 1 << k
        return out

    def fullmatch(self, subject: str) -> bool:
        live = self.start
        for ch in subject:
            hit = live & self.by_char[ch]
            live = 0
            while hit:
                low = hit & -hit
                live |= self.after[low.bit_length() - 1]
                hit ^= low
            if not live:
                return False
        return bool(live & self.match_bit)


def solve(data: str) -> str:
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    out = []
    i = 0
    while i < len(lines):
        pattern = lines[i]
        k = int(lines[i + 1])
        subjects = lines[i + 2:i + 2 + k]
        i += 2 + k
        try:
            m = Matcher(Parser(pattern).parse())
        except Invalid:
            out.append("INVALID")
            continue
        for s in subjects:
            out.append("YES" if m.fullmatch(s) else "NO")
    return "".join(x + "\n" for x in out)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
