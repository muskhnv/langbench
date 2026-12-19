Approach: validate each pattern with a recursive-descent parser, build a position (Glushkov) automaton over the expanded pattern, and match subjects with a lazily built DFA. The DFA's states are bitmasks of positions.

**Parsing.** The parser follows the grammar directly and builds an AST.
- Any rule violation raises an exception, and that pattern prints `INVALID`.
- This covers bad escapes, a quantifier with nothing to repeat, malformed or out-of-range bounds, stray `)`, `]` or `}`, empty or unterminated classes, and reversed ranges.
- Each class becomes a set of character codes, complemented over 0–127 when negated, since subjects are printable ASCII.

**Expansion.** Every quantifier is rewritten into concatenation, star and optional nodes, giving each copy of an atom its own position:
- `X{m,n}` becomes m copies of X followed by n−m copies of `X?`.
- `X{m,}` becomes m copies of X followed by `X*`.
- `+` is `{1,}`, `*` is `{0,}` and `?` is `{0,1}`.

The problem guarantees that valid patterns stay small after this rewriting.

**Automaton construction.** Two passes over the expanded tree:
1. Bottom-up: compute `nullable` and `first` for each node.
2. Top-down: compute `ext`, the set of positions that can directly follow the node.
   - For a leaf, `ext` is its follow set.
   - For star, the child's `ext` is `first(child) | ext`.
   - For concatenation, each child's `ext` comes from the suffix to its right.
   - An END bit marks positions where a match may finish.

This avoids touching every position in each `last` set at each level. Position 0 is a virtual start whose follow set is `first(root)`, plus END if the root is nullable.

**Matching.**
- A DFA state is a bitmask of positions.
- Moving on character `c` takes the union of the follow sets of the state's positions, then ANDs it with the mask of positions whose atom accepts `c`.
- Character masks are computed lazily, by grouping atoms that have identical character sets.
- Transitions are cached using small state ids, and the dead state stops the scan early.
- The total work stays within the problem's bound on size × subject length.

**Edge case.** A group with `k = 0` is only validated, never built.

```python
import sys, threading

ESC = set('\\.[]()|*+?{}^-')
ALLCH = frozenset(chr(i) for i in range(128))

class Bad(Exception):
    pass

def parse(p):
    n = len(p)
    pos = [0]

    def regex():
        brs = [branch()]
        while pos[0] < n and p[pos[0]] == '|':
            pos[0] += 1
            brs.append(branch())
        if len(brs) == 1:
            return brs[0]
        return ('A', brs)

    def branch():
        ps = []
        while pos[0] < n and p[pos[0]] not in '|)':
            ps.append(piece())
        if len(ps) == 1:
            return ps[0]
        return ('C', ps)

    def readnum(j):
        s = j
        while j < n and '0' <= p[j] <= '9':
            j += 1
        if j == s:
            raise Bad()
        v = int(p[s:j])
        if v > 100:
            raise Bad()
        return v, j

    def piece():
        a = atom()
        while pos[0] < n and p[pos[0]] in '*+?{':
            c = p[pos[0]]
            if c == '*':
                a = ('Q', a, 0, None); pos[0] += 1
            elif c == '+':
                a = ('Q', a, 1, None); pos[0] += 1
            elif c == '?':
                a = ('Q', a, 0, 1); pos[0] += 1
            else:
                j = pos[0] + 1
                m, j = readnum(j)
                if j >= n:
                    raise Bad()
                if p[j] == '}':
                    a = ('Q', a, m, m); pos[0] = j + 1
                elif p[j] == ',':
                    j += 1
                    if j >= n:
                        raise Bad()
                    if p[j] == '}':
                        a = ('Q', a, m, None); pos[0] = j + 1
                    else:
                        mx, j = readnum(j)
                        if j >= n or p[j] != '}':
                            raise Bad()
                        if m > mx:
                            raise Bad()
                        a = ('Q', a, m, mx); pos[0] = j + 1
                else:
                    raise Bad()
        return a

    def atom():
        i = pos[0]
        c = p[i]
        if c == '(':
            pos[0] = i + 1
            r = regex()
            if pos[0] >= n or p[pos[0]] != ')':
                raise Bad()
            pos[0] += 1
            return r
        if c == '.':
            pos[0] = i + 1
            return ('L', ALLCH)
        if c == '\\':
            if i + 1 >= n or p[i + 1] not in ESC:
                raise Bad()
            pos[0] = i + 2
            return ('L', frozenset(p[i + 1]))
        if c == '[':
            return cls()
        if c in '*+?{}]':
            raise Bad()
        pos[0] = i + 1
        return ('L', frozenset(c))

    def cls():
        i = pos[0] + 1
        neg = False
        if i < n and p[i] == '^':
            neg = True
            i += 1
        chars = set()
        cnt = 0

        def readc(i):
            if i >= n:
                raise Bad()
            c = p[i]
            if c == '\\':
                if i + 1 >= n or p[i + 1] not in ESC:
                    raise Bad()
                return p[i + 1], i + 2
            return c, i + 1

        while True:
            if i >= n:
                raise Bad()
            c = p[i]
            if c == ']':
                break
            x, i = readc(i)
            if i < n and p[i] == '-' and i + 1 < n and p[i + 1] != ']':
                y, i = readc(i + 1)
                if ord(x) > ord(y):
                    raise Bad()
                for o in range(ord(x), ord(y) + 1):
                    chars.add(chr(o))
            else:
                chars.add(x)
            cnt += 1
        if cnt == 0:
            raise Bad()
        pos[0] = i + 1
        if neg:
            return ('L', ALLCH - frozenset(chars))
        return ('L', frozenset(chars))

    try:
        r = regex()
        if pos[0] != n:
            return None
        return r
    except Bad:
        return None


def build(ast):
    posset = [None]  # position 0 start

    def expand(nd):
        t = nd[0]
        if t == 'L':
            posset.append(nd[1])
            return ['P', len(posset) - 1]
        if t == 'C':
            return ['C', [expand(x) for x in nd[1]]]
        if t == 'A':
            return ['A', [expand(x) for x in nd[1]]]
        _, x, m, mx = nd
        ch = [expand(x) for _ in range(m)]
        if mx is None:
            ch.append(['S', expand(x)])
        else:
            for _ in range(mx - m):
                ch.append(['O', expand(x)])
        if len(ch) == 1:
            return ch[0]
        return ['C', ch]

    root = expand(ast)

    def p1(nd):
        t = nd[0]
        if t == 'P':
            r = (False, 1 << nd[1])
        elif t == 'C':
            nul = True; f = 0
            for c in nd[1]:
                cn, cf = p1(c)
                if nul:
                    f |= cf
                nul = nul and cn
            r = (nul, f)
        elif t == 'A':
            nul = False; f = 0
            for c in nd[1]:
                cn, cf = p1(c)
                f |= cf
                nul = nul or cn
            r = (nul, f)
        else:
            cn, cf = p1(nd[1])
            r = (True, cf)
        nd.append(r[0]); nd.append(r[1])
        return r

    rn, rf = p1(root)
    N = len(posset) - 1
    END = 1 << (N + 1)
    fol = [0] * (N + 1)

    def p2(nd, ext):
        t = nd[0]
        if t == 'P':
            fol[nd[1]] = ext
        elif t == 'A':
            for c in nd[1]:
                p2(c, ext)
        elif t == 'S':
            c = nd[1]
            p2(c, c[-1] | ext)
        elif t == 'O':
            p2(nd[1], ext)
        else:
            cur = ext
            for c in reversed(nd[1]):
                p2(c, cur)
                if c[-2]:
                    cur = c[-1] | cur
                else:
                    cur = c[-1]

    p2(root, END)
    fol[0] = rf | (END if rn else 0)
    acc = 0
    for q in range(N + 1):
        if fol[q] & END:
            acc |= 1 << q
    groups = {}
    for q in range(1, N + 1):
        s = posset[q]
        groups[s] = groups.get(s, 0) | (1 << q)
    return fol, acc, list(groups.items())


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    idx = 0
    L = len(lines)
    while idx < L:
        pat = lines[idx]
        if pat.endswith('\r'):
            pat = pat[:-1]
        k = int(lines[idx + 1].strip())
        subs = lines[idx + 2: idx + 2 + k]
        idx += 2 + k
        ast = parse(pat)
        if ast is None:
            out.append("INVALID")
            continue
        if k == 0:
            continue
        fol, acc, groups = build(ast)
        cmask = {}
        ids = {1: 0, 0: 1}
        masks = [1, 0]
        trans = [{}, {}]
        unions = [None, 0]
        for s in subs:
            sid = 0
            for c in s:
                t = trans[sid]
                nid = t.get(c)
                if nid is None:
                    u = unions[sid]
                    if u is None:
                        S = masks[sid]
                        u = 0
                        while S:
                            low = S & -S
                            u |= fol[low.bit_length() - 1]
                            S ^= low
                        unions[sid] = u
                    cm = cmask.get(c)
                    if cm is None:
                        cm = 0
                        for cs, pm in groups:
                            if c in cs:
                                cm |= pm
                        cmask[c] = cm
                    nm = u & cm
                    nid = ids.get(nm)
                    if nid is None:
                        nid = len(masks)
                        ids[nm] = nid
                        masks.append(nm)
                        trans.append({})
                        unions.append(None)
                    t[c] = nid
                sid = nid
                if sid == 1:
                    break
            out.append("YES" if masks[sid] & acc else "NO")
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))


sys.setrecursionlimit(1000000)
threading.stack_size(512 * 1024 * 1024)
th = threading.Thread(target=main)
th.start()
th.join()
```