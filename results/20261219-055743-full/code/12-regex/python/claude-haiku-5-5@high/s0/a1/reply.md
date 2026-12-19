```python
import sys

ESC = set('\\.[]()|*+?{}^-')
SPECIAL = set('\\.[]()|*+?{}[')
FULL = (1 << 256) - 1


class Invalid(Exception):
    pass


class Parser:
    def __init__(self, s):
        self.s = s
        self.n = len(s)
        self.p = 0

    def parse(self):
        node = self.regex()
        if self.p != self.n:
            raise Invalid()
        return node

    def regex(self):
        branches = [self.branch()]
        while self.p < self.n and self.s[self.p] == '|':
            self.p += 1
            branches.append(self.branch())
        if len(branches) == 1:
            return branches[0]
        return ('alt', branches)

    def branch(self):
        pieces = []
        while self.p < self.n and self.s[self.p] not in '|)':
            pieces.append(self.piece())
        if not pieces:
            return ('empty',)
        if len(pieces) == 1:
            return pieces[0]
        return ('cat', pieces)

    def piece(self):
        node = self.atom()
        s = self.s
        while self.p < self.n and s[self.p] in '*+?{':
            c = s[self.p]
            if c == '*':
                self.p += 1
                node = ('rep', node, 0, None)
            elif c == '+':
                self.p += 1
                node = ('rep', node, 1, None)
            elif c == '?':
                self.p += 1
                node = ('rep', node, 0, 1)
            else:
                self.p += 1
                start = self.p
                while self.p < self.n and '0' <= s[self.p] <= '9':
                    self.p += 1
                if self.p == start:
                    raise Invalid()
                m = int(s[start:self.p])
                if self.p < self.n and s[self.p] == '}':
                    self.p += 1
                    if m > 100:
                        raise Invalid()
                    node = ('rep', node, m, m)
                elif self.p < self.n and s[self.p] == ',':
                    self.p += 1
                    if self.p < self.n and s[self.p] == '}':
                        self.p += 1
                        if m > 100:
                            raise Invalid()
                        node = ('rep', node, m, None)
                    else:
                        st2 = self.p
                        while self.p < self.n and '0' <= s[self.p] <= '9':
                            self.p += 1
                        if self.p == st2:
                            raise Invalid()
                        nn = int(s[st2:self.p])
                        if self.p < self.n and s[self.p] == '}':
                            self.p += 1
                        else:
                            raise Invalid()
                        if m > 100 or nn > 100 or nn < m:
                            raise Invalid()
                        node = ('rep', node, m, nn)
                else:
                    raise Invalid()
        return node

    def atom(self):
        s = self.s
        c = s[self.p]
        if c == '(':
            self.p += 1
            inner = self.regex()
            if self.p >= self.n or s[self.p] != ')':
                raise Invalid()
            self.p += 1
            return inner
        if c == '.':
            self.p += 1
            return ('lit', FULL)
        if c == '\\':
            if self.p + 1 < self.n and s[self.p + 1] in ESC:
                m = 1 << ord(s[self.p + 1])
                self.p += 2
                return ('lit', m)
            raise Invalid()
        if c == '[':
            return self.cls()
        if c in SPECIAL:
            raise Invalid()
        self.p += 1
        return ('lit', 1 << ord(c))

    def classchar(self):
        s = self.s
        if s[self.p] == '\\':
            if self.p + 1 < self.n and s[self.p + 1] in ESC:
                v = ord(s[self.p + 1])
                self.p += 2
                return v
            raise Invalid()
        v = ord(s[self.p])
        self.p += 1
        return v

    def cls(self):
        s = self.s
        n = self.n
        self.p += 1
        neg = False
        if self.p < n and s[self.p] == '^':
            neg = True
            self.p += 1
        mask = 0
        count = 0
        while True:
            if self.p >= n:
                raise Invalid()
            if s[self.p] == ']':
                if count == 0:
                    raise Invalid()
                self.p += 1
                break
            x = self.classchar()
            count += 1
            if self.p + 1 < n and s[self.p] == '-' and s[self.p + 1] != ']':
                self.p += 1
                y = self.classchar()
                if x > y:
                    raise Invalid()
                mask |= ((1 << (y + 1)) - 1) ^ ((1 << x) - 1)
            else:
                mask |= 1 << x
        if neg:
            mask = FULL ^ mask
        return ('lit', mask)


class Builder:
    def __init__(self):
        self.cs = []
        self.fo = []

    def addfollow(self, L, F):
        if not F:
            return
        fo = self.fo
        x = L
        while x:
            low = x & -x
            fo[low.bit_length() - 1] |= F
            x ^= low

    def cat(self, A, B):
        an, af, al = A
        bn, bf, bl = B
        if bf and al:
            self.addfollow(al, bf)
        return (an and bn, af | (bf if an else 0), bl | (al if bn else 0))

    def build(self, node):
        t = node[0]
        if t == 'empty':
            return (True, 0, 0)
        if t == 'lit':
            i = len(self.cs)
            self.cs.append(node[1])
            self.fo.append(0)
            b = 1 << i
            return (False, b, b)
        if t == 'cat':
            res = (True, 0, 0)
            for ch in node[1]:
                res = self.cat(res, self.build(ch))
            return res
        if t == 'alt':
            N = False
            F = 0
            L = 0
            for ch in node[1]:
                a, f, l = self.build(ch)
                N = N or a
                F |= f
                L |= l
            return (N, F, L)
        if t == 'opt':
            a, f, l = self.build(node[1])
            return (True, f, l)
        if t == 'rep':
            child, m, nn = node[1], node[2], node[3]
            res = (True, 0, 0)
            for _ in range(m):
                res = self.cat(res, self.build(child))
            if nn is None:
                a, f, l = self.build(child)
                self.addfollow(l, f)
                res = self.cat(res, (True, f, l))
            else:
                for _ in range(nn - m):
                    a, f, l = self.build(child)
                    res = self.cat(res, (True, f, l))
            return res
        raise Invalid()


def main():
    sys.setrecursionlimit(20000)
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    i = 0
    L_ = len(lines)
    while i < L_:
        pat = lines[i]
        k = int(lines[i + 1])
        subs = lines[i + 2:i + 2 + k]
        i += 2 + k
        try:
            tree = Parser(pat).parse()
        except Invalid:
            out.append('INVALID')
            continue
        bld = Builder()
        N, F, Lm = bld.build(tree)
        cs = bld.cs
        fo = bld.fo
        cache = {}

        def getcm(ch):
            m = cache.get(ch)
            if m is None:
                bit = 1 << ord(ch)
                m = 0
                for idx, c in enumerate(cs):
                    if c & bit:
                        m |= 1 << idx
                cache[ch] = m
            return m

        for s in subs:
            if not s:
                out.append('YES' if N else 'NO')
                continue
            cur = 0
            ok = True
            for idx, ch in enumerate(s):
                m = getcm(ch)
                if idx == 0:
                    cur = F & m
                else:
                    nxt = 0
                    x = cur
                    while x:
                        low = x & -x
                        nxt |= fo[low.bit_length() - 1]
                        x ^= low
                    cur = nxt & m
                if not cur:
                    ok = False
                    break
            if ok and (cur & Lm):
                out.append('YES')
            else:
                out.append('NO')
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))


main()
```