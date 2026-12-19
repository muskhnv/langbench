## Approach

**Parsing.** A recursive-descent parser builds an AST from the grammar: alternation, concatenation, postfix quantifiers (stacked allowed), groups, `.`, escapes, and classes. Any grammar or rule violation raises an internal `Inv` exception, which yields `INVALID` for that group. Classes are handled as sets of printable ASCII characters. Negation is taken against the printable range (32 to 126), which covers every subject character.

**NFA construction.** The AST compiles to a Thompson-style NFA with epsilon edges. Each character state holds one (charset, target) edge. Counted repetition `X{m,n}` expands to `m` copies of `X` followed by `n-m` optional copies, and `X{m,}` expands to `m` copies followed by a star. The problem's size limits keep this expansion small.

**Matching.** Matching uses a lazily built DFA: each reachable set of NFA states is cached, keyed by `(state_set, char)`. Each subject is simulated character by character, and a subject matches only if the accepting state is in the final set. Repeated transitions become dictionary lookups, and the cache is shared across the subjects of one group. Per-pattern work stays within the NFA-simulation bound that the input constraints provide.

**Input.** Lines are split on `\n` and the trailing empty artifact is dropped. Empty lines are meaningful (empty patterns and subjects), so nothing else is stripped. For an invalid pattern, its `k` subject lines are skipped but not evaluated.

I traced the sample input by hand (including the `a+?` and empty-pattern groups) and it produces the expected 12 lines. I have not executed the code.

```python
import sys

PRINT = frozenset(chr(i) for i in range(32, 127))
ESC = set('\\.[]()|*+?{}^-')


class Inv(Exception):
    pass


class Parser:
    def __init__(self, p):
        self.p = p
        self.n = len(p)
        self.i = 0

    def regex(self):
        br = [self.branch()]
        while self.i < self.n and self.p[self.i] == '|':
            self.i += 1
            br.append(self.branch())
        if len(br) == 1:
            return br[0]
        return ('alt', br)

    def branch(self):
        items = []
        while self.i < self.n and self.p[self.i] not in '|)':
            items.append(self.piece())
        return ('cat', items)

    def piece(self):
        a = self.atom()
        while self.i < self.n and self.p[self.i] in '*+?{':
            c = self.p[self.i]
            if c == '*':
                lo, hi = 0, None
                self.i += 1
            elif c == '+':
                lo, hi = 1, None
                self.i += 1
            elif c == '?':
                lo, hi = 0, 1
                self.i += 1
            else:
                lo, hi = self.bounds()
            a = ('rep', a, lo, hi)
        return a

    def bounds(self):
        p = self.p
        n = self.n
        j = self.i + 1
        st = j
        while j < n and '0' <= p[j] <= '9':
            j += 1
        if j == st:
            raise Inv()
        m = int(p[st:j])
        if j >= n:
            raise Inv()
        if p[j] == '}':
            hi = m
            j += 1
        elif p[j] == ',':
            j += 1
            if j < n and p[j] == '}':
                hi = None
                j += 1
            else:
                st2 = j
                while j < n and '0' <= p[j] <= '9':
                    j += 1
                if j == st2:
                    raise Inv()
                hi = int(p[st2:j])
                if j >= n or p[j] != '}':
                    raise Inv()
                j += 1
                if m > hi:
                    raise Inv()
        else:
            raise Inv()
        if m > 100 or (hi is not None and hi > 100):
            raise Inv()
        self.i = j
        return m, hi

    def clschar(self):
        p = self.p
        if p[self.i] == '\\':
            if self.i + 1 >= self.n or p[self.i + 1] not in ESC:
                raise Inv()
            ch = p[self.i + 1]
            self.i += 2
            return ch
        ch = p[self.i]
        self.i += 1
        return ch

    def cls(self):
        p = self.p
        n = self.n
        self.i += 1
        neg = False
        if self.i < n and p[self.i] == '^':
            neg = True
            self.i += 1
        chars = set()
        cnt = 0
        while True:
            if self.i >= n:
                raise Inv()
            c = p[self.i]
            if c == ']':
                if cnt == 0:
                    raise Inv()
                self.i += 1
                break
            x = self.clschar()
            if self.i < n and p[self.i] == '-':
                if self.i + 1 >= n:
                    raise Inv()
                if p[self.i + 1] != ']':
                    self.i += 1
                    y = self.clschar()
                    if ord(x) > ord(y):
                        raise Inv()
                    for code in range(ord(x), ord(y) + 1):
                        chars.add(chr(code))
                    cnt += 1
                    continue
            chars.add(x)
            cnt += 1
        S = (PRINT - chars) if neg else chars
        return ('set', frozenset(S))

    def atom(self):
        p = self.p
        c = p[self.i]
        if c == '(':
            self.i += 1
            r = self.regex()
            if self.i >= self.n or p[self.i] != ')':
                raise Inv()
            self.i += 1
            return r
        if c == '.':
            self.i += 1
            return ('set', PRINT)
        if c == '\\':
            if self.i + 1 >= self.n or p[self.i + 1] not in ESC:
                raise Inv()
            ch = p[self.i + 1]
            self.i += 2
            return ('set', frozenset(ch))
        if c == '[':
            return self.cls()
        if c in '*+?{}]':
            raise Inv()
        self.i += 1
        return ('set', frozenset(c))


def parse(p):
    P = Parser(p)
    ast = P.regex()
    if P.i != P.n:
        raise Inv()
    return ast


def build(ast):
    eps = []
    che = []

    def new():
        eps.append([])
        che.append(None)
        return len(eps) - 1

    def comp(node):
        k = node[0]
        if k == 'set':
            s = new()
            e = new()
            che[s] = (node[1], e)
            return s, e
        if k == 'cat':
            s = new()
            cur = s
            for ch in node[1]:
                cs, ce = comp(ch)
                eps[cur].append(cs)
                cur = ce
            return s, cur
        if k == 'alt':
            s = new()
            e = new()
            for b in node[1]:
                cs, ce = comp(b)
                eps[s].append(cs)
                eps[ce].append(e)
            return s, e
        # rep
        _, X, lo, hi = node
        s = new()
        cur = s
        for _ in range(lo):
            cs, ce = comp(X)
            eps[cur].append(cs)
            cur = ce
        if hi is None:
            a = new()
            b = new()
            cs, ce = comp(X)
            eps[a].append(cs)
            eps[a].append(b)
            eps[ce].append(cs)
            eps[ce].append(b)
            eps[cur].append(a)
            cur = b
        else:
            for _ in range(hi - lo):
                a = new()
                b = new()
                cs, ce = comp(X)
                eps[a].append(cs)
                eps[a].append(b)
                eps[ce].append(b)
                eps[cur].append(a)
                cur = b
        return s, cur

    S, E = comp(ast)
    return eps, che, S, E


def make_closure(eps):
    def closure(states):
        seen = set(states)
        stack = list(seen)
        while stack:
            u = stack.pop()
            for v in eps[u]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        return frozenset(seen)
    return closure


def solve():
    data = sys.stdin.read()
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    idx = 0
    L = len(lines)
    while idx < L:
        pat = lines[idx]
        k = int(lines[idx + 1].strip())
        subs = lines[idx + 2: idx + 2 + k]
        idx += 2 + k
        try:
            ast = parse(pat)
        except Inv:
            out.append('INVALID')
            continue
        eps, che, S, E = build(ast)
        closure = make_closure(eps)
        start = closure([S])
        cache = {}
        for sub in subs:
            cur = start
            for c in sub:
                key = (cur, c)
                nxt = cache.get(key)
                if nxt is None:
                    tg = []
                    for u in cur:
                        x = che[u]
                        if x is not None and c in x[0]:
                            tg.append(x[1])
                    nxt = closure(tg)
                    cache[key] = nxt
                cur = nxt
                if not cur:
                    break
            if cur and E in cur:
                out.append('YES')
            else:
                out.append('NO')
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))


solve()
```