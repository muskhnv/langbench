The simulation keeps directories as shared, copy-on-write nodes. This makes `cp -r` cheap even on large subtrees.

**Representation**
- Each directory is a `Dir` holding a children dict, the total size of all files below it, and an `owner`.
- A directory is changed in place only if its `owner` is the parent it was reached from.
- `mut_path` walks from `/` and clones any directory on the way that is not owned by its current parent. The clone copies only the dict.
- Files are plain integers (their size). Changing a file means putting a new integer into its parent's dict.

**Operations**
- `cp` shares the source node and sets its `owner` to `None`. Both the original and the copy are then cloned lazily, the first time either one is changed.
- Directory totals are updated along the path from `/` after each change, so `du` takes constant time.
- The working directory is stored as a list of names, and every path is resolved by walking from `/`, so cloning a node does not break it.
- After `mv`, the stored names of the working directory are rewritten when the moved entry is it or one of its ancestors.
- Path checks such as `into own subtree`, `busy` and "is SRC itself" compare lists of names.

```python
import sys, re

class Dir:
    __slots__ = ('ch', 'tot', 'owner')
    def __init__(s, ch, tot, owner):
        s.ch = ch; s.tot = tot; s.owner = owner

class E(Exception):
    pass

NAME_RE = re.compile(r'[A-Za-z0-9._][A-Za-z0-9._-]{0,31}')
SIZE_RE = re.compile(r'[0-9]{1,10}')
SPLIT_RE = re.compile(r'[ \t]+')

root = Dir({}, 0, None)
cwd = []

def valid_path(p):
    for c in p.split('/'):
        if c and not NAME_RE.fullmatch(c):
            return False
    return True

def ro_walk(names):
    nodes = [root]
    for nm in names:
        nodes.append(nodes[-1].ch[nm])
    return nodes

def mut_path(names):
    p = root
    res = [p]
    for nm in names:
        c = p.ch[nm]
        if c.owner is not p:
            c = Dir(c.ch.copy(), c.tot, p)
            p.ch[nm] = c
        res.append(c)
        p = c
    return res

def add_tot(nodes, d):
    if d:
        for n in nodes:
            n.tot += d

def resolve(path, allow_new):
    comps = [c for c in path.split('/') if c]
    if path.startswith('/'):
        names = []; nodes = [root]
    else:
        names = list(cwd); nodes = ro_walk(cwd)
    cur = nodes[-1]
    n = len(comps)
    for i, c in enumerate(comps):
        if type(cur) is int:
            raise E('not a directory')
        if c == '.':
            continue
        if c == '..':
            if names:
                names.pop(); nodes.pop()
            cur = nodes[-1]
            continue
        child = cur.ch.get(c)
        if child is None:
            if i == n - 1 and allow_new:
                return ('new', names, nodes, c)
            raise E('no such file or directory')
        names.append(c); nodes.append(child); cur = child
    if path.endswith('/') and type(cur) is int:
        raise E('not a directory')
    return ('ok', names, nodes, None)

def sz(x):
    return x if type(x) is int else x.tot

def main():
    global cwd
    data = sys.stdin.read().split('\n')
    out = []
    counts = {'pwd': (0, 0), 'cd': (1, 1), 'mkdir': (1, 1), 'touch': (2, 2), 'rm': (1, 1),
              'mv': (2, 2), 'cp': (2, 2), 'ls': (0, 1), 'du': (0, 1), 'find': (0, 1)}
    for line in data:
        line = line.rstrip('\r').strip(' \t')
        if not line:
            continue
        toks = SPLIT_RE.split(line)
        cmd = toks[0]
        args = toks[1:]
        try:
            if cmd not in counts:
                raise E('unknown command')
            opt = False
            if args:
                if (cmd == 'mkdir' and args[0] == '-p') or (cmd in ('rm', 'cp') and args[0] == '-r'):
                    opt = True
                    args = args[1:]
            lo, hi = counts[cmd]
            if not (lo <= len(args) <= hi):
                raise E('usage')
            if cmd == 'touch':
                if not valid_path(args[0]):
                    raise E('invalid path')
                if not SIZE_RE.fullmatch(args[1]) or int(args[1]) > 1000000000:
                    raise E('invalid size')
            else:
                for a in args:
                    if not valid_path(a):
                        raise E('invalid path')
            if cmd == 'pwd':
                out.append('/' + '/'.join(cwd))
            elif cmd == 'cd':
                k, names, nodes, _ = resolve(args[0], False)
                if type(nodes[-1]) is int:
                    raise E('not a directory')
                cwd = names
            elif cmd == 'mkdir':
                path = args[0]
                if not opt:
                    k, names, nodes, c = resolve(path, True)
                    if k == 'ok':
                        raise E('already exists')
                    mp = mut_path(names)
                    p = mp[-1]
                    p.ch[c] = Dir({}, 0, p)
                else:
                    comps = [c for c in path.split('/') if c]
                    if path.startswith('/'):
                        names = []
                    else:
                        names = list(cwd)
                    nodes = mut_path(names)
                    for c in comps:
                        cur = nodes[-1]
                        if c == '.':
                            continue
                        if c == '..':
                            if len(nodes) > 1:
                                nodes.pop()
                            continue
                        child = cur.ch.get(c)
                        if child is None:
                            child = Dir({}, 0, cur)
                            cur.ch[c] = child
                        elif type(child) is int:
                            raise E('not a directory')
                        elif child.owner is not cur:
                            child = Dir(child.ch.copy(), child.tot, cur)
                            cur.ch[c] = child
                        nodes.append(child)
            elif cmd == 'touch':
                path = args[0]
                size = int(args[1])
                k, names, nodes, c = resolve(path, True)
                if k == 'new':
                    if path.endswith('/'):
                        raise E('no such file or directory')
                    mp = mut_path(names)
                    mp[-1].ch[c] = size
                    add_tot(mp, size)
                else:
                    node = nodes[-1]
                    if type(node) is not int:
                        raise E('is a directory')
                    mp = mut_path(names[:-1])
                    mp[-1].ch[names[-1]] = size
                    add_tot(mp, size - node)
            elif cmd == 'rm':
                k, names, nodes, _ = resolve(args[0], False)
                node = nodes[-1]
                if type(node) is not int:
                    if not opt:
                        raise E('is a directory')
                    if cwd[:len(names)] == names:
                        raise E('busy')
                mp = mut_path(names[:-1])
                del mp[-1].ch[names[-1]]
                add_tot(mp, -sz(node))
            elif cmd == 'mv' or cmd == 'cp':
                src, dst = args
                k, snames, snodes, _ = resolve(src, False)
                S = snodes[-1]
                sdir = type(S) is not int
                if cmd == 'cp' and not opt and sdir:
                    raise E('is a directory')
                k2, dnames, dnodes, c = resolve(dst, True)
                if k2 == 'new':
                    if dst.endswith('/'):
                        raise E('no such file or directory')
                    T = dnames; Tnode = dnodes[-1]; N = c
                else:
                    D = dnodes[-1]
                    if type(D) is int:
                        T = dnames[:-1]; Tnode = dnodes[-2]; N = dnames[-1]
                    else:
                        T = dnames; Tnode = D; N = None
                if sdir and T[:len(snames)] == snames:
                    raise E('into own subtree')
                if N is None:
                    N = snames[-1]
                existing = Tnode.ch.get(N)
                if existing is not None:
                    if T + [N] == snames:
                        continue
                    if sdir or type(existing) is not int:
                        raise E('already exists')
                s_size = sz(S)
                if cmd == 'mv':
                    sp = mut_path(snames[:-1])
                    obj = sp[-1].ch.pop(snames[-1])
                    add_tot(sp, -s_size)
                    tp = mut_path(T)
                    old = tp[-1].ch.get(N)
                    delta = s_size - (old if old is not None else 0)
                    tp[-1].ch[N] = obj
                    add_tot(tp, delta)
                    if sdir:
                        if obj.owner is sp[-1]:
                            obj.owner = tp[-1]
                        if cwd[:len(snames)] == snames:
                            cwd = T + [N] + cwd[len(snames):]
                else:
                    if sdir:
                        S.owner = None
                    tp = mut_path(T)
                    old = tp[-1].ch.get(N)
                    delta = s_size - (old if old is not None else 0)
                    tp[-1].ch[N] = S
                    add_tot(tp, delta)
            elif cmd == 'ls':
                path = args[0] if args else '.'
                k, names, nodes, _ = resolve(path, False)
                node = nodes[-1]
                if type(node) is int:
                    out.append('%s %d' % (names[-1], node))
                else:
                    ch = node.ch
                    for name in sorted(ch):
                        v = ch[name]
                        if type(v) is int:
                            out.append('%s %d' % (name, v))
                        else:
                            out.append(name + '/')
            elif cmd == 'du':
                path = args[0] if args else '.'
                k, names, nodes, _ = resolve(path, False)
                out.append(str(sz(nodes[-1])))
            elif cmd == 'find':
                path = args[0] if args else '.'
                k, names, nodes, _ = resolve(path, False)
                base = '/' + '/'.join(names)
                stack = [(base, nodes[-1])]
                while stack:
                    p, nd = stack.pop()
                    if type(nd) is int:
                        out.append(p)
                    else:
                        if p == '/':
                            out.append('/')
                            pre = ''
                        else:
                            out.append(p + '/')
                            pre = p
                        ch = nd.ch
                        for name in sorted(ch, reverse=True):
                            stack.append((pre + '/' + name, ch[name]))
        except E as e:
            out.append('error: %s: %s' % (cmd, e.args[0]))
    if out:
        sys.stdout.write('\n'.join(out) + '\n')

main()
```