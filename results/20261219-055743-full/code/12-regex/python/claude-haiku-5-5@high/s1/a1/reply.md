```python
import sys
import re

PRINT = frozenset(chr(c) for c in range(32, 127))
ESC = frozenset('\\.[]()|*+?{}^-')
QRX = re.compile(r'\{([0-9]+)(,([0-9]*))?\}')


class Invalid(Exception):
    pass


def bits(m):
    while m:
        low = m & -m
        yield low.bit_length() - 1
        m ^= low


class Parser:
    def __init__(self, p):
        self.p = p
        self.n = len(p)
        self.i = 0

    def regex(self, depth):
        br = [self.branch(depth)]
        while self.i < self.n and self.p[self.i] == '|':
            self.i += 1
            br.append(self.branch(depth))
        return ('alt', br) if len(br) > 1 else br[0]

    def branch(self, depth):
        items = []
        while self.i < self.n and self.p[self.i] not in '|)':
            items.append(self.piece(depth))
        return ('cat', items)

    def clsch(self, i):
        p = self.p
        if i >= self.n:
            raise Invalid
        c = p[i]
        if c == '\\':
            if i + 1 >= self.n or p[i + 1] not in ESC:
                raise Invalid
            return p[i + 1], i + 2
        return c, i + 1

    def cls(self):
        p = self.p
        n = self.n
        i = self.i + 1
        neg = False
        if i < n and p[i] == '^':
            neg = True
            i += 1
        chars = set()
        count = 0
        while True:
            if i >= n:
                raise Invalid
            if p[i] == ']':
                i += 1
                break
            x, i = self.clsch(i)
            if i + 1 < n and p[i] == '-' and p[i + 1] != ']':
                y, i = self.clsch(i + 1)
                if ord(x) > ord(y):
                    raise Invalid
                for code in range(ord(x), ord(y) + 1):
                    chars.add(chr(code))
            else:
                chars.add(x)
            count += 1
        if count == 0:
            raise Invalid
        self.i = i
        if neg:
            return ('set', frozenset(PRINT - frozenset(chars)))
        return ('set', frozenset(chars))

    def piece(self, depth):
        p = self.p
        i = self.i
        c = p[i]
        if c in '*+?{}]':
            raise Invalid
        if c == '(':
            self.i += 1
            node = self.regex(depth + 1)
            if self.i >= self.n or p[self.i] != ')':
                raise Invalid
            self.i += 1
        elif c == '.':
            node = ('set', PRINT)
            self.i += 1
        elif c == '[':
            node = self.cls()
        elif c == '\\':
            if i + 1 >= self.n or p[i + 1] not in ESC:
                raise Invalid
            node = ('set', frozenset(p[i + 1]))
            self.i += 2
        else:
            node = ('set', frozenset(c))
            self.i += 1
        while self.i < self.n and p[self.i] in '*+?{':
            ch = p[self.i]
            if ch == '*':
                lo, hi = 0, None
                self.i += 1
            elif ch == '+':
                lo, hi = 1, None
                self.i += 1
            elif ch == '?':
                lo, hi = 0, 1
                self.i += 1
            else:
                m = QRX.match(p, self.i)
                if not m:
                    raise Invalid
                lo = int(m.group(1))
                if m.group(2) is None:
                    hi = lo
                elif m.group(3) == '':
                    hi = None
                else:
                    hi = int(m.group(3))
                if lo > 100 or (hi is not None and (hi > 100 or hi < lo)):
                    raise Invalid
                self.i = m.end()
            node = ('rep', node, lo, hi)
        return node


def has_pos(node):
    t = node[0]
    if t == 'set':
        return True
    if t == 'cat':
        return any(has_pos(c) for c in node[1])
    if t == 'alt':
        return any(has_pos(c) for c in node[1])
    # rep
    return node[3] != 0 and has_pos(node[1])


def cat(acc, nxt, follow):
    nul, first, last = acc
    n2, f2, l2 = nxt
    if last:
        for p in bits(last):
            follow[p] |= f2
    return (nul and n2, first | (f2 if nul else 0), l2 | (last if n2 else 0))


def build(node, atoms, follow):
    t = node[0]
    if t == 'set':
        p = len(atoms)
        atoms.append(node[1])
        follow.append(0)
        b = 1 << p
        return (False, b, b)
    if t == 'cat':
        acc = (True, 0, 0)
        for ch in node[1]:
            acc = cat(acc, build(ch, atoms, follow), follow)
        return acc
    if t == 'alt':
        nul = False
        f = 0
        l = 0
        for ch in node[1]:
            a, b, c = build(ch, atoms, follow)
            nul = nul or a
            f |= b
            l |= c
        return (nul, f, l)
    child, lo, hi = node[1], node[2], node[3]
    if hi == 0 or not has_pos(child):
        return (True, 0, 0)
    acc = (True, 0, 0)
    for _ in range(lo):
        acc = cat(acc, build(child, atoms, follow), follow)
    if hi is None:
        a, f, l = build(child, atoms, follow)
        for p in bits(l):
            follow[p] |= f
        acc = cat(acc, (True, f, l), follow)
    else:
        for _ in range(hi - lo):
            a, f, l = build(child, atoms, follow)
            acc = cat(acc, (True, f, l), follow)
    return acc


def compile_pattern(p):
    parser = Parser(p)
    tree = parser.regex(0)
    if parser.i != parser.n:
        raise Invalid
    atoms = []
    follow = []
    rootnull, first, last = build(tree, atoms, follow)
    n = len(atoms)
    follow.append(first)
    start = 1 << n
    trans = {}
    mcache = {}

    def getM(ch):
        m = mcache.get(ch)
        if m is None:
            m = 0
            for q, s in enumerate(atoms):
                if ch in s:
                    m |= 1 << q
            mcache[ch] = m
        return m

    def match(s):
        S = start
        for ch in s:
            key = (S, ch)
            T = trans.get(key)
            if T is None:
                T = 0
                m = S
                while m:
                    low = m & -m
                    T |= follow[low.bit_length() - 1]
                    m ^= low
                T &= getM(ch)
                trans[key] = T
            S = T
            if not S:
                return False
        return (S & last) != 0 or (((S >> n) & 1) == 1 and rootnull)

    return match


def main():
    data = sys.stdin.read()
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    idx = 0
    L = len(lines)
    while idx < L:
        if idx + 1 >= L:
            break
        pat = lines[idx]
        try:
            k = int(lines[idx + 1].strip())
        except ValueError:
            k = 0
        idx += 2
        subs = lines[idx: idx + k]
        idx += k
        try:
            matcher = compile_pattern(pat)
        except Invalid:
            out.append('INVALID')
            continue
        except RecursionError:
            out.append('INVALID')
            continue
        for s in subs:
            out.append('YES' if matcher(s) else 'NO')
    if out:
        sys.stdout.write('\n'.join(out) + '\n')


main()
```