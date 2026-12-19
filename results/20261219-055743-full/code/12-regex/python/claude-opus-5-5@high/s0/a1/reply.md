The approach builds a position automaton (Glushkov) with bitmasks and simulates it as a lazily built DFA, so there is no backtracking.

**Parsing.** A recursive-descent parser follows the grammar. It raises an error on any rule violation: bad escapes, empty or unterminated classes, reversed ranges, bad or out-of-range bounds, quantifiers with nothing to repeat, stray `)`, `]` or `}`.

**Automaton construction.** Each character-matching atom becomes one position, a bit in a Python big integer. Bit 0 is the start state.
- `X{m,n}` is expanded into fresh copies: `m` copies of X, then `n−m` optional copies.
- `X*`, `X+` and the open-ended tail of `X{m,}` are a single copy with a loop from its last positions back to its first positions.
- For each node, `build` returns whether it matches the empty string, its first positions and its last positions. It records follow edges as it goes.
- In a concatenation, edges go from each item's last positions to the first positions of the following items, continuing past nullable ones. This keeps construction cost near-linear.

**Matching.** A state is a set of positions. The next state is `followUnion(S) & charMask[c]`.
- `followUnion(S)` is cached per state, which gives a lazy DFA.
- It is computed via lazily filled 8-bit chunk tables, so each computation costs about `n/8` big-int ORs.
- The subject matches if the final state intersects the last positions of the whole pattern. If the pattern matches the empty string, bit 0 also counts.

```python
import sys

class Bad(Exception):
    pass

ESC = set('\\.[]()|*+?{}^-')
DIG = set('0123456789')
ALL = 0
for _c in range(32, 127):
    ALL |= 1 << _c

def parse(p):
    L = len(p)
    pos = [0]

    def parse_regex():
        br = [parse_branch()]
        while pos[0] < L and p[pos[0]] == '|':
            pos[0] += 1
            br.append(parse_branch())
        if len(br) == 1:
            return br[0]
        return ('alt', br)

    def parse_branch():
        items = []
        while pos[0] < L and p[pos[0]] not in '|)':
            items.append(parse_piece())
        if len(items) == 1:
            return items[0]
        return ('cat', items)

    def read_num():
        i = pos[0]
        j = i
        while i < L and p[i] in DIG:
            i += 1
        if i == j:
            raise Bad()
        pos[0] = i
        return int(p[j:i])

    def parse_piece():
        c = p[pos[0]]
        if c in '*+?{}]':
            raise Bad()
        atom = parse_atom()
        while pos[0] < L and p[pos[0]] in '*+?{':
            c = p[pos[0]]
            pos[0] += 1
            if c == '*':
                atom = ('rep', atom, 0, None)
            elif c == '+':
                atom = ('rep', atom, 1, None)
            elif c == '?':
                atom = ('rep', atom, 0, 1)
            else:
                m = read_num()
                if pos[0] >= L:
                    raise Bad()
                if p[pos[0]] == '}':
                    n = m
                    pos[0] += 1
                elif p[pos[0]] == ',':
                    pos[0] += 1
                    if pos[0] < L and p[pos[0]] in DIG:
                        n = read_num()
                    else:
                        n = None
                    if pos[0] >= L or p[pos[0]] != '}':
                        raise Bad()
                    pos[0] += 1
                else:
                    raise Bad()
                if m > 100:
                    raise Bad()
                if n is not None and (n > 100 or m > n):
                    raise Bad()
                atom = ('rep', atom, m, n)
        return atom

    def class_char():
        # returns code; assumes current is not ']' and not at end
        i = pos[0]
        c = p[i]
        if c == '\\':
            if i + 1 >= L or p[i + 1] not in ESC:
                raise Bad()
            pos[0] = i + 2
            return ord(p[i + 1])
        pos[0] = i + 1
        return ord(c)

    def parse_class():
        # pos at after '['
        neg = False
        if pos[0] < L and p[pos[0]] == '^':
            neg = True
            pos[0] += 1
        mask = 0
        cnt = 0
        while True:
            if pos[0] >= L:
                raise Bad()
            if p[pos[0]] == ']':
                pos[0] += 1
                break
            x = class_char()
            i = pos[0]
            if i < L and p[i] == '-' and i + 1 < L and p[i + 1] != ']':
                pos[0] = i + 1
                y = class_char()
                if x > y:
                    raise Bad()
                for k in range(x, y + 1):
                    mask |= 1 << k
            else:
                mask |= 1 << x
            cnt += 1
        if cnt == 0:
            raise Bad()
        if neg:
            mask = ALL & ~mask
        else:
            mask &= ALL
        return ('set', mask)

    def parse_atom():
        c = p[pos[0]]
        if c == '(':
            pos[0] += 1
            r = parse_regex()
            if pos[0] >= L or p[pos[0]] != ')':
                raise Bad()
            pos[0] += 1
            return ('grp', r)
        if c == '.':
            pos[0] += 1
            return ('set', ALL)
        if c == '\\':
            i = pos[0]
            if i + 1 >= L or p[i + 1] not in ESC:
                raise Bad()
            pos[0] = i + 2
            return ('set', (1 << ord(p[i + 1])) & ALL)
        if c == '[':
            pos[0] += 1
            return parse_class()
        if c == ')':
            raise Bad()
        pos[0] += 1
        return ('set', (1 << ord(c)) & ALL)

    r = parse_regex()
    if pos[0] != L:
        raise Bad()
    return r

def compile_pat(tree):
    follow = [0]
    psets = [0]

    def addedge(Lm, F):
        if not F:
            return
        fl = follow
        while Lm:
            low = Lm & -Lm
            fl[low.bit_length() - 1] |= F
            Lm ^= low

    def concat(items):
        n = len(items)
        if n == 0:
            return (True, 0, 0)
        if n == 1:
            return items[0]
        suf = 0
        for k in range(n - 1, -1, -1):
            nl, f, l = items[k]
            if k < n - 1:
                addedge(l, suf)
            if nl:
                suf = suf | f
            else:
                suf = f
        first = suf
        nullable = all(it[0] for it in items)
        last = 0
        for k in range(n - 1, -1, -1):
            nl, f, l = items[k]
            last |= l
            if not nl:
                break
        return (nullable, first, last)

    def build(node):
        t = node[0]
        if t == 'set':
            ps = len(follow)
            follow.append(0)
            psets.append(node[1])
            b = 1 << ps
            return (False, b, b)
        if t == 'grp':
            return build(node[1])
        if t == 'alt':
            nl = False; f = 0; l = 0
            for ch in node[1]:
                a, b, c = build(ch)
                nl = nl or a; f |= b; l |= c
            return (nl, f, l)
        if t == 'cat':
            return concat([build(ch) for ch in node[1]])
        # rep
        X, m, n = node[1], node[2], node[3]
        if n is None:
            items = [build(X) for _ in range(max(m - 1, 0))]
            a, b, c = build(X)
            addedge(c, b)
            if m == 0:
                a = True
            items.append((a, b, c))
            return concat(items)
        items = [build(X) for _ in range(m)]
        for _ in range(n - m):
            a, b, c = build(X)
            items.append((True, b, c))
        return concat(items)

    nl, f, l = build(tree)
    follow[0] = f
    acc = l | (1 if nl else 0)
    return follow, psets, acc

def main():
    sys.setrecursionlimit(20000)
    data = sys.stdin.buffer.read().decode('latin-1')
    if data and not data.endswith('\n'):
        data += '\n'
    lines = data.split('\n')
    nl = len(lines) - 1
    idx = 0
    out = []
    while idx < nl:
        pat = lines[idx]; idx += 1
        if idx >= nl:
            break
        k = int(lines[idx].strip()); idx += 1
        subs = lines[idx:idx + k]; idx += k
        try:
            tree = parse(pat)
        except Bad:
            out.append('INVALID')
            continue
        if k == 0:
            continue
        follow, psets, acc = compile_pat(tree)
        npos = len(follow)
        # char masks
        bymask = {}
        for ps in range(1, npos):
            m = psets[ps]
            bymask[m] = bymask.get(m, 0) | (1 << ps)
        cmc = [0] * 128
        for m, bits in bymask.items():
            mm = m
            while mm:
                low = mm & -mm
                cmc[low.bit_length() - 1] |= bits
                mm ^= low
        cm = {}
        for c in range(32, 127):
            cm[chr(c)] = cmc[c]
        nb = (npos + 7) // 8
        tbl = [dict() for _ in range(nb)]
        fcache = {}

        def compute(S):
            r = 0
            bs = S.to_bytes(nb, 'little')
            for i, byte in enumerate(bs):
                if byte:
                    d = tbl[i]
                    v = d.get(byte)
                    if v is None:
                        v = 0
                        base = i * 8
                        for j in range(8):
                            if (byte >> j) & 1:
                                v |= follow[base + j]
                        d[byte] = v
                    r |= v
            return r

        cmget = cm.get
        for s in subs:
            S = 1
            fg = fcache.get
            for ch in s:
                f = fg(S)
                if f is None:
                    f = compute(S)
                    if len(fcache) > 200000:
                        fcache.clear()
                    fcache[S] = f
                S = f & cmget(ch, 0)
                if not S:
                    break
            out.append('YES' if S & acc else 'NO')
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

main()
```