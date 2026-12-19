The approach is to parse each pattern by recursive descent, build a position automaton (Glushkov construction) with bitsets, and run it as a lazily built, cached DFA. This avoids backtracking entirely.

**Parsing.**
- A recursive-descent parser follows the grammar and raises an error on any invalid construct. That covers stray `)`, `}` or `]`, quantifiers with nothing to repeat, and malformed or out-of-range bounds. It also covers bad escapes, and empty, unterminated or reversed classes.
- If the pattern is invalid, the program prints `INVALID` and skips the group's subjects.

**Automaton construction.**
- The syntax tree is expanded the way the size rule describes, and every character-matching atom becomes a numbered position.
- First, last and follow sets are stored as integer bitmasks. Only the needed copies are built:
  - `X{m,}` becomes `m-1` copies followed by one copy with a loop.
  - Optional copies are nested, `X(X(X)?)?`, so building them stays cheap.
- If a group has no subjects, only the parse is done.

**Matching.**
- A DFA state is the set of positions just consumed; the start state is an extra position.
- Each transition is computed once: take the union of the follow sets of the current positions, then intersect it with the positions that match the character.
- Transitions are cached, and the cache is reset if it grows too large.
- A state accepts when it contains a last position, or when it is the start state and the pattern accepts the empty string.

```python
import sys

def main():
    sys.setrecursionlimit(100000)
    ESC = set('\\.[]()|*+?{}^-')
    ALL = 0
    for c in range(32, 127):
        ALL |= 1 << c

    class Invalid(Exception):
        pass

    def parse(p):
        n = len(p)
        pos = 0

        def cc():
            nonlocal pos
            if pos >= n:
                raise Invalid
            c = p[pos]
            if c == '\\':
                if pos + 1 < n and p[pos + 1] in ESC:
                    pos += 2
                    return p[pos - 1]
                raise Invalid
            if c == ']':
                raise Invalid
            pos += 1
            return c

        def regex():
            nonlocal pos
            br = [branch()]
            while pos < n and p[pos] == '|':
                pos += 1
                br.append(branch())
            return br[0] if len(br) == 1 else ('alt', br)

        def branch():
            pieces = []
            while pos < n and p[pos] not in '|)':
                pieces.append(piece())
            return ('cat', pieces)

        def readnum(i):
            j = i
            while j < n and p[j].isdigit():
                j += 1
            if j == i:
                raise Invalid
            v = int(p[i:j])
            if v > 100:
                raise Invalid
            return v, j

        def piece():
            nonlocal pos
            node = atom()
            while pos < n:
                c = p[pos]
                if c == '*':
                    node = ('rep', node, 0, None); pos += 1
                elif c == '+':
                    node = ('rep', node, 1, None); pos += 1
                elif c == '?':
                    node = ('rep', node, 0, 1); pos += 1
                elif c == '{':
                    m, j = readnum(pos + 1)
                    if j >= n:
                        raise Invalid
                    if p[j] == '}':
                        node = ('rep', node, m, m); pos = j + 1
                    elif p[j] == ',':
                        j += 1
                        if j >= n:
                            raise Invalid
                        if p[j] == '}':
                            node = ('rep', node, m, None); pos = j + 1
                        else:
                            mx, j = readnum(j)
                            if j >= n or p[j] != '}':
                                raise Invalid
                            if m > mx:
                                raise Invalid
                            node = ('rep', node, m, mx); pos = j + 1
                    else:
                        raise Invalid
                else:
                    break
            return node

        def atom():
            nonlocal pos
            c = p[pos]
            if c == '(':
                pos += 1
                r = regex()
                if pos >= n or p[pos] != ')':
                    raise Invalid
                pos += 1
                return r
            if c in '*+?{}])':
                raise Invalid
            if c == '.':
                pos += 1
                return ('lit', ALL)
            if c == '\\':
                if pos + 1 < n and p[pos + 1] in ESC:
                    pos += 2
                    return ('lit', 1 << ord(p[pos - 1]))
                raise Invalid
            if c == '[':
                pos += 1
                neg = False
                if pos < n and p[pos] == '^':
                    neg = True
                    pos += 1
                mask = 0
                items = 0
                while True:
                    if pos >= n:
                        raise Invalid
                    if p[pos] == ']':
                        if items == 0:
                            raise Invalid
                        pos += 1
                        break
                    x = cc()
                    if pos + 1 < n and p[pos] == '-' and p[pos + 1] != ']':
                        pos += 1
                        y = cc()
                        ox, oy = ord(x), ord(y)
                        if ox > oy:
                            raise Invalid
                        mask |= ((1 << (oy + 1)) - 1) ^ ((1 << ox) - 1)
                    else:
                        mask |= 1 << ord(x)
                    items += 1
                if neg:
                    mask = ALL & ~mask
                return ('lit', mask)
            pos += 1
            return ('lit', 1 << ord(c))

        r = regex()
        if pos != n:
            raise Invalid
        return r

    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    L = len(lines)
    out = []
    idx = 0
    while idx < L:
        pat = lines[idx]
        k = int(lines[idx + 1])
        subjects = lines[idx + 2: idx + 2 + k]
        idx += 2 + k
        try:
            tree = parse(pat)
        except Invalid:
            out.append("INVALID")
            continue
        if k == 0:
            continue

        posmask = []
        follow = []

        def addfollow(lastm, firstm):
            if not firstm:
                return
            m = lastm
            while m:
                low = m & -m
                follow[low.bit_length() - 1] |= firstm
                m ^= low

        def cat(a, b):
            addfollow(a[2], b[1])
            return (a[0] and b[0], a[1] | (b[1] if a[0] else 0), b[2] | (a[2] if b[0] else 0))

        def build(node):
            t = node[0]
            if t == 'lit':
                pp = len(posmask)
                posmask.append(node[1])
                follow.append(0)
                b = 1 << pp
                return (False, b, b)
            if t == 'cat':
                acc = (True, 0, 0)
                for ch in node[1]:
                    acc = cat(acc, build(ch))
                return acc
            if t == 'alt':
                nl = False; f = 0; l = 0
                for ch in node[1]:
                    r = build(ch)
                    nl = nl or r[0]; f |= r[1]; l |= r[2]
                return (nl, f, l)
            X, m, n = node[1], node[2], node[3]
            if n is None:
                if m == 0:
                    nl, f, l = build(X)
                    addfollow(l, f)
                    return (True, f, l)
                acc = (True, 0, 0)
                for _ in range(m - 1):
                    acc = cat(acc, build(X))
                nl, f, l = build(X)
                addfollow(l, f)
                return cat(acc, (nl, f, l))
            acc = (True, 0, 0)
            for _ in range(m):
                acc = cat(acc, build(X))
            opt = (True, 0, 0)
            for _ in range(n - m):
                r = build(X)
                c2 = cat(r, opt)
                opt = (True, c2[1], c2[2])
            return cat(acc, opt)

        nullable, first, last = build(tree)
        npos = len(posmask)
        START = 1 << npos
        follow.append(first)
        lastm = last | (START if nullable else 0)
        groups = {}
        for i, mk in enumerate(posmask):
            groups[mk] = groups.get(mk, 0) | (1 << i)
        glist = list(groups.items())
        cmcache = {}

        def cmget(ch):
            v = cmcache.get(ch)
            if v is None:
                code = ord(ch)
                v = 0
                for mk, bits in glist:
                    if (mk >> code) & 1:
                        v |= bits
                cmcache[ch] = v
            return v

        def computeF(A):
            F = 0
            m = A
            while m:
                low = m & -m
                F |= follow[low.bit_length() - 1]
                m ^= low
            return F

        def reset():
            st = [0, START]
            ids = {0: 0, START: 1}
            Fs = [0, first]
            tr = [{}, {}]
            acc = [False, bool(START & lastm)]
            return st, ids, Fs, tr, acc

        states, ids, Fs, trans, accs = reset()
        LIMIT = 60000
        for s in subjects:
            if len(states) > LIMIT:
                states, ids, Fs, trans, accs = reset()
            cur = 1
            for ch in s:
                d = trans[cur]
                t = d.get(ch)
                if t is None:
                    nA = Fs[cur] & cmget(ch)
                    t = ids.get(nA)
                    if t is None:
                        t = len(states)
                        ids[nA] = t
                        states.append(nA)
                        Fs.append(computeF(nA))
                        trans.append({})
                        accs.append(bool(nA & lastm))
                    d[ch] = t
                cur = t
                if cur == 0:
                    break
            out.append("YES" if accs[cur] else "NO")

    sys.stdout.write("\n".join(out) + ("\n" if out else ""))

main()
```