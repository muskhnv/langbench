The approach is a direct simulation on a tree of node objects, with a few choices to keep it fast:

- **Working directory as a node.** The working directory is held as a reference to a node, not a string. When it or an ancestor is moved or renamed, `pwd` still reports the same entry at its new location.
- **Path resolution.**
  - Paths are split at `/` and empty parts are dropped.
  - Components are processed left to right, giving the errors in the order the spec lists them.
  - Optionally, a missing last name is reported as a "new path" (parent plus new name). Whether it ended with `/` is returned too, so only `mkdir` accepts that form.
- **Cached subtree totals.** Every node stores the total file size of its subtree. Adding, removing or resizing anything updates its ancestors, at most 100 levels. `du` is then O(1) per call instead of a full tree walk.
- **Copies.** `cp -r` builds a new subtree iteratively, so the copy and the original are independent.
- **Order of checks.** Each command checks, in order: unknown command, then usage (a recognized option is only the first argument), then path validity left to right, then size, then the command's own steps.

```python
import sys

class Node:
    __slots__ = ('name', 'parent', 'children', 'size', 'total')
    def __init__(self, name, parent, is_dir, size=0):
        self.name = name
        self.parent = parent
        self.children = {} if is_dir else None
        self.size = size
        self.total = 0 if is_dir else size

NAMECH = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-")

def valid_name(c):
    if not (1 <= len(c) <= 32): return False
    if c[0] == '-' or c == '.' or c == '..': return False
    for ch in c:
        if ch not in NAMECH: return False
    return True

def valid_path(p):
    for c in p.split('/'):
        if c and c != '.' and c != '..' and not valid_name(c):
            return False
    return True

def valid_size(s):
    if not (1 <= len(s) <= 10): return False
    for ch in s:
        if ch not in '0123456789': return False
    return int(s) <= 1000000000

root = Node('', None, True)
cwd = root

def propagate(node, delta):
    while node is not None:
        node.total += delta
        node = node.parent

def attach(parent, name, node):
    parent.children[name] = node
    node.parent = parent
    node.name = name
    propagate(parent, node.total)

def detach(node):
    p = node.parent
    del p.children[node.name]
    node.parent = None
    propagate(p, -node.total)

def resolve(path, allow_new):
    comps = [c for c in path.split('/') if c]
    trailing = path.endswith('/')
    cur = root if path.startswith('/') else cwd
    last = len(comps) - 1
    for i, c in enumerate(comps):
        if cur.children is None:
            return ('err', 'not a directory')
        if c == '.':
            continue
        if c == '..':
            if cur.parent is not None:
                cur = cur.parent
            continue
        ch = cur.children.get(c)
        if ch is None:
            if i == last and allow_new:
                return ('new', cur, c, trailing)
            return ('err', 'no such file or directory')
        cur = ch
    if trailing and cur.children is None:
        return ('err', 'not a directory')
    return ('node', cur)

def abspath(node):
    parts = []
    while node.parent is not None:
        parts.append(node.name)
        node = node.parent
    if not parts: return '/'
    return '/' + '/'.join(reversed(parts))

def is_ancestor_or_self(anc, node):
    while node is not None:
        if node is anc: return True
        node = node.parent
    return False

def deep_copy(src):
    new = Node(src.name, None, src.children is not None, src.size)
    new.total = src.total
    stack = [(src, new)]
    while stack:
        s, d = stack.pop()
        if s.children is not None:
            for nm, ch in s.children.items():
                nc = Node(nm, d, ch.children is not None, ch.size)
                nc.total = ch.total
                d.children[nm] = nc
                if ch.children:
                    stack.append((ch, nc))
    return new

CMDS = {'pwd', 'cd', 'mkdir', 'touch', 'rm', 'mv', 'cp', 'ls', 'du', 'find'}

def main():
    global cwd
    data = sys.stdin.buffer.read().decode('ascii', 'replace').split('\n')
    out = []
    for line in data:
        toks = line.replace('\t', ' ').split(' ')
        toks = [t for t in toks if t]
        if not toks: continue
        cmd = toks[0]; args = toks[1:]
        if cmd not in CMDS:
            out.append("error: %s: unknown command" % cmd); continue
        def err(r):
            out.append("error: %s: %s" % (cmd, r))
        opt = False
        if cmd == 'mkdir' and args and args[0] == '-p':
            opt = True; args = args[1:]
        elif cmd in ('rm', 'cp') and args and args[0] == '-r':
            opt = True; args = args[1:]
        n = len(args)
        if cmd == 'pwd': ok = n == 0
        elif cmd in ('cd', 'mkdir', 'rm'): ok = n == 1
        elif cmd in ('touch', 'mv', 'cp'): ok = n == 2
        else: ok = n <= 1
        if not ok:
            err('usage'); continue
        paths = args[:1] if cmd == 'touch' else args
        bad = False
        for p in paths:
            if not valid_path(p):
                bad = True; break
        if bad:
            err('invalid path'); continue
        if cmd == 'touch' and not valid_size(args[1]):
            err('invalid size'); continue

        if cmd == 'pwd':
            out.append(abspath(cwd))
        elif cmd == 'cd':
            r = resolve(args[0], False)
            if r[0] == 'err': err(r[1]); continue
            if r[1].children is None: err('not a directory'); continue
            cwd = r[1]
        elif cmd == 'mkdir':
            path = args[0]
            if opt:
                cur = root if path.startswith('/') else cwd
                e = None
                for c in path.split('/'):
                    if not c: continue
                    if cur.children is None:
                        e = 'not a directory'; break
                    if c == '.': continue
                    if c == '..':
                        if cur.parent is not None: cur = cur.parent
                        continue
                    ch = cur.children.get(c)
                    if ch is None:
                        ch = Node(c, None, True)
                        attach(cur, c, ch)
                    elif ch.children is None:
                        e = 'not a directory'; break
                    cur = ch
                if e: err(e)
            else:
                r = resolve(path, True)
                if r[0] == 'err': err(r[1]); continue
                if r[0] == 'node': err('already exists'); continue
                attach(r[1], r[2], Node(r[2], None, True))
        elif cmd == 'touch':
            r = resolve(args[0], True)
            sz = int(args[1])
            if r[0] == 'err': err(r[1]); continue
            if r[0] == 'new':
                if r[3]: err('no such file or directory'); continue
                attach(r[1], r[2], Node(r[2], None, False, sz))
            else:
                nd = r[1]
                if nd.children is not None: err('is a directory'); continue
                delta = sz - nd.size
                nd.size = sz
                propagate(nd, delta)
        elif cmd == 'rm':
            r = resolve(args[0], False)
            if r[0] == 'err': err(r[1]); continue
            nd = r[1]
            if nd.children is not None:
                if not opt: err('is a directory'); continue
                if is_ancestor_or_self(nd, cwd): err('busy'); continue
            detach(nd)
        elif cmd in ('mv', 'cp'):
            r = resolve(args[0], False)
            if r[0] == 'err': err(r[1]); continue
            src = r[1]
            if cmd == 'cp' and not opt and src.children is not None:
                err('is a directory'); continue
            r2 = resolve(args[1], True)
            if r2[0] == 'err': err(r2[1]); continue
            if r2[0] == 'new':
                if r2[3]: err('no such file or directory'); continue
                T, N = r2[1], r2[2]
            else:
                d = r2[1]
                if d.children is not None:
                    T, N = d, src.name
                else:
                    T, N = d.parent, d.name
            if src.children is not None and is_ancestor_or_self(src, T):
                err('into own subtree'); continue
            ex = T.children.get(N)
            if ex is not None:
                if ex is src: continue
                if ex.children is not None or src.children is not None:
                    err('already exists'); continue
                detach(ex)
            if cmd == 'mv':
                detach(src)
                attach(T, N, src)
            else:
                c = deep_copy(src)
                attach(T, N, c)
        elif cmd == 'ls':
            r = resolve(args[0] if args else '.', False)
            if r[0] == 'err': err(r[1]); continue
            nd = r[1]
            if nd.children is None:
                out.append("%s %d" % (nd.name, nd.size))
            else:
                ch = nd.children
                for k in sorted(ch):
                    c = ch[k]
                    if c.children is None:
                        out.append("%s %d" % (k, c.size))
                    else:
                        out.append(k + '/')
        elif cmd == 'du':
            r = resolve(args[0] if args else '.', False)
            if r[0] == 'err': err(r[1]); continue
            out.append(str(r[1].total))
        elif cmd == 'find':
            r = resolve(args[0] if args else '.', False)
            if r[0] == 'err': err(r[1]); continue
            nd = r[1]
            p = abspath(nd)
            if nd is root:
                stack = [(nd, '')]
            else:
                stack = [(nd, p)]
            while stack:
                x, xp = stack.pop()
                if x.children is None:
                    out.append(xp)
                else:
                    out.append(xp + '/' if x is not root else '/')
                    ch = x.children
                    for k in sorted(ch, reverse=True):
                        stack.append((ch[k], xp + '/' + k))
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

main()
```