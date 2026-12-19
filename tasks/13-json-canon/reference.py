from __future__ import annotations

import re
import sys

sys.setrecursionlimit(10000)

WS = re.compile(r"[ \t\n]*")
PLAIN = re.compile(r'[^"\\\x00-\x1f]*')  # characters a string may hold unescaped
DIGITS = re.compile(r"[0-9]*")
HEX = "0123456789abcdefABCDEF"
SHORT = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}

# canonical string escaping: only '"', '\' and U+0000..U+001F
ESC = {ord('"'): '\\"', ord("\\"): "\\\\", 8: "\\b", 12: "\\f", 10: "\\n", 13: "\\r", 9: "\\t"}
for _c in range(0x20):
    ESC.setdefault(_c, "\\u%04x" % _c)


class SyntaxErr(Exception):
    def __init__(self, pos: int):
        self.pos = pos  # index (in characters) of the first character that cannot continue a valid text


def enc(s: str) -> str:
    return '"' + s.translate(ESC) + '"'


class Parser:
    def __init__(self, s: str):
        self.s = s
        self.n = len(s)
        self.surrogate = None  # index of the backslash of the first unpaired surrogate escape
        self.dup = None  # first duplicate key, in input order of its second occurrence

    def ws(self, i: int) -> int:
        return WS.match(self.s, i).end()

    def value(self, i: int) -> tuple[str, int]:
        """Parse a value starting at i (no leading whitespace). Returns (canonical text, end index)."""
        s, n = self.s, self.n
        if i >= n:
            raise SyntaxErr(i)
        c = s[i]
        if c == "{":
            return self.obj(i)
        if c == "[":
            return self.arr(i)
        if c == '"':
            v, j = self.string(i)
            return enc(v), j
        if c == "-" or "0" <= c <= "9":
            j = self.number(i)
            return s[i:j], j
        for lit in ("true", "false", "null"):
            if c == lit[0]:
                for k in range(1, len(lit)):
                    if i + k >= n or s[i + k] != lit[k]:
                        raise SyntaxErr(i + k)
                return lit, i + len(lit)
        raise SyntaxErr(i)

    def number(self, i: int) -> int:
        s, n = self.s, self.n
        j = i
        if s[j] == "-":
            j += 1
        if j < n and s[j] == "0":
            j += 1
        elif j < n and "1" <= s[j] <= "9":
            j = DIGITS.match(s, j + 1).end()
        else:
            raise SyntaxErr(j)
        if j < n and s[j] == ".":
            j += 1
            if not (j < n and "0" <= s[j] <= "9"):
                raise SyntaxErr(j)
            j = DIGITS.match(s, j).end()
        if j < n and s[j] in "eE":
            j += 1
            if j < n and s[j] in "+-":
                j += 1
            if not (j < n and "0" <= s[j] <= "9"):
                raise SyntaxErr(j)
            j = DIGITS.match(s, j).end()
        return j

    def string(self, i: int) -> tuple[str, int]:
        """s[i] == '"'. Returns (decoded value, index after the closing quote)."""
        s, n = self.s, self.n
        parts = []  # str pieces, or (code unit, backslash index) for \u escapes
        j = i + 1
        while True:
            k = PLAIN.match(s, j).end()
            if k > j:
                parts.append(s[j:k])
            j = k
            if j >= n:
                raise SyntaxErr(j)
            c = s[j]
            if c == '"':
                j += 1
                break
            if c != "\\":
                raise SyntaxErr(j)  # raw control character
            if j + 1 >= n:
                raise SyntaxErr(j + 1)
            e = s[j + 1]
            if e in SHORT:
                parts.append(SHORT[e])
                j += 2
            elif e == "u":
                for k in range(j + 2, j + 6):
                    if k >= n or s[k] not in HEX:
                        raise SyntaxErr(k)
                parts.append((int(s[j + 2:j + 6], 16), j))
                j += 6
            else:
                raise SyntaxErr(j + 1)
        out = []
        p = 0
        while p < len(parts):
            x = parts[p]
            p += 1
            if isinstance(x, str):
                out.append(x)
                continue
            u, at = x
            if 0xD800 <= u <= 0xDBFF and p < len(parts) and isinstance(parts[p], tuple) and 0xDC00 <= parts[p][0] <= 0xDFFF:
                out.append(chr(0x10000 + ((u - 0xD800) << 10) + (parts[p][0] - 0xDC00)))
                p += 1
            elif 0xD800 <= u <= 0xDFFF:
                if self.surrogate is None:
                    self.surrogate = at
                out.append("\ufffd")  # placeholder; the document will be rejected anyway
            else:
                out.append(chr(u))
        return "".join(out), j

    def arr(self, i: int) -> tuple[str, int]:
        s = self.s
        j = self.ws(i + 1)
        items = []
        if j < self.n and s[j] == "]":
            return "[]", j + 1
        while True:
            v, j = self.value(j)
            items.append(v)
            j = self.ws(j)
            if j < self.n and s[j] == ",":
                j = self.ws(j + 1)
                continue
            if j < self.n and s[j] == "]":
                return "[" + ",".join(items) + "]", j + 1
            raise SyntaxErr(j)

    def obj(self, i: int) -> tuple[str, int]:
        s = self.s
        j = self.ws(i + 1)
        members = []
        seen = set()
        if j < self.n and s[j] == "}":
            return "{}", j + 1
        while True:
            if not (j < self.n and s[j] == '"'):
                raise SyntaxErr(j)
            ks = j
            key, j = self.string(j)
            kid = key
            if kid in seen and self.dup is None:
                self.dup = key
            seen.add(kid)
            j = self.ws(j)
            if not (j < self.n and s[j] == ":"):
                raise SyntaxErr(j)
            j = self.ws(j + 1)
            v, j = self.value(j)
            members.append((key, v, ks))
            j = self.ws(j)
            if j < self.n and s[j] == ",":
                j = self.ws(j + 1)
                continue
            if j < self.n and s[j] == "}":
                break
            raise SyntaxErr(j)
        members.sort(key=lambda m: m[0])
        return "{" + ",".join(enc(k) + ":" + v for k, v, _ in members) + "}", j + 1


def offset(data: str, i: int) -> int:
    """Character index -> byte offset in the UTF-8 input."""
    return len(data[:i].encode("utf-8"))


def solve(data: str) -> str:
    p = Parser(data)
    try:
        text, j = p.value(p.ws(0))
        j = p.ws(j)
        if j != len(data):
            raise SyntaxErr(j)
    except SyntaxErr as e:
        return f"ERROR {offset(data, e.pos)}\n"
    if p.surrogate is not None:
        return f"SURROGATE {offset(data, p.surrogate)}\n"
    if p.dup is not None:
        return f"DUPLICATE {enc(p.dup)}\n"
    return text + "\n"


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(solve(sys.stdin.read()))
