The program keeps the file system as a tree of node objects and handles each command in the order of checks given in the statement.

- **Nodes:** every node stores its name, its parent, a dict of children (`None` for a file), and `tot`. For a file, `tot` is its size; for a directory, it is the total size of all files below it.
- **Keeping `du` fast:** `tot` is updated by walking up the ancestors whenever a file is created, resized or removed, or a subtree is moved or copied. Depth is at most 100, so each update is cheap and `du` is O(1).
- **Working directory:** it is held as a node, not a string. It therefore follows `mv` automatically, and `pwd` rebuilds the path by walking up from it.
- **Path resolution:** `resolve` follows the spec's rules for `.`, `..`, files met mid-path and trailing slashes. When a new path is allowed, it returns `(None, parent, name, trailing)`. `mkdir` accepts a trailing slash on a new path; `touch` and the destinations of `mv` and `cp` reject it with `no such file or directory`.
- **`mv` / `cp` checks:** the target directory and name are worked out first. Then come the `into own subtree` check (walk up from the target), the "same entry" no-op, `already exists`, and file-over-file replacement.
- **`rm -r` busy check:** walk up from the working directory and see whether the directory is on that chain.
- **`find`:** iterative preorder using a stack, with each directory's children sorted by name.

```python
import sys, re

NAME_RE = re.compile(r'[A-Za-z0-9._][A-Za-z0-9._\-]{0,31}\Z')
SIZE_RE = re.compile(r'[0-9]{1,10}\Z')

class Node:
    __slots__ = ('name', 'parent', 'children', 'tot')
    def __init__(self, name, parent, is_dir, size=0):
        self.name = name
        self.parent = parent
        self.children = {} if is_dir else None
        self.tot = size

class Err(Exception):
    pass

root = Node('', None, True)
cwd = root

def is_name(c):
    return c != '.' and c != '..' and NAME_RE.match(c) is not None

def valid_path(p):
    for c in p.split('/'):
        if c == '' or c == '.' or c == '..':
            continue
        if not NAME_RE.match(c):
            return False
    return True

def resolve(path, allow_new):
    trailing = path.endswith('/')
    comps = [c for c in path.split('/') if c]
    cur = root if path.startswith('/') else cwd
    n = len(comps)
    for i, c in enumerate(comps):
        if cur.children is None:
            raise Err('not a directory')
        if c == '.':
            continue
        if c == '..':
            if cur.parent is not None:
                cur = cur.parent
            continue
        ch = cur.children.get(c)
        if ch is None:
            if allow_new and i == n - 1:
                return (None, cur, c, trailing)
            raise Err('no such file or directory')
        cur = ch
    if trailing and cur.children is None:
        raise Err('not a directory')
    return (cur, None, None, trailing)

def add(node, delta):
    while node is not None:
        node.tot += delta
        node = node.parent

def abspath(node):
    parts = []
    while node.parent is not None:
        parts.append(node.name)
        node = node.parent
    if not parts:
        return '/'
    return '/' + '/'.join(reversed(parts))

def copy(node, name, parent):
    if node.children is None:
        nn = Node(name, parent, False, node.tot)
        return nn
    nn = Node(name, parent, True)
    nn.tot = node.tot
    for k, ch in node.children.items():
        nn.children[k] = copy(ch, k, nn)
    return nn

def is_ancestor_or_self(a, b):
    # is a == b or a ancestor of b
    while b is not None:
        if b is a:
            return True
        b = b.parent
    return False

COUNTS = {'pwd': (0, 0), 'cd': (1, 1), 'mkdir': (1, 1), 'touch': (2, 2), 'rm': (1, 1),
          'mv': (2, 2), 'cp': (2, 2), 'ls': (0, 1), 'du': (0, 1), 'find': (0, 1)}
OPTS = {'mkdir': '-p', 'rm': '-r', 'cp': '-r'}

out = []
splitter = re.compile(r'[ \t]+')

def run(cmd, args):
    global cwd
    opt = False
    if cmd in OPTS and args and args[0] == OPTS[cmd]:
        opt = True
        args = args[1:]
    lo, hi = COUNTS[cmd]
    if not (lo <= len(args) <= hi):
        raise Err('usage')
    if cmd == 'touch':
        if not valid_path(args[0]):
            raise Err('invalid path')
        s = args[1]
        if not SIZE_RE.match(s) or int(s) > 1000000000:
            raise Err('invalid size')
    else:
        for a in args:
            if not valid_path(a):
                raise Err('invalid path')
    if cmd == 'pwd':
        out.append(abspath(cwd))
    elif cmd == 'cd':
        node = resolve(args[0], False)[0]
        if node.children is None:
            raise Err('not a directory')
        cwd = node
    elif cmd == 'mkdir':
        p = args[0]
        if opt:
            comps = [c for c in p.split('/') if c]
            cur = root if p.startswith('/') else cwd
            for c in comps:
                if cur.children is None:
                    raise Err('not a directory')
                if c == '.':
                    continue
                if c == '..':
                    if cur.parent is not None:
                        cur = cur.parent
                    continue
                ch = cur.children.get(c)
                if ch is None:
                    ch = Node(c, cur, True)
                    cur.children[c] = ch
                elif ch.children is None:
                    raise Err('not a directory')
                cur = ch
        else:
            node, par, nm, tr = resolve(p, True)
            if node is not None:
                raise Err('already exists')
            par.children[nm] = Node(nm, par, True)
    elif cmd == 'touch':
        size = int(args[1])
        node, par, nm, tr = resolve(args[0], True)
        if node is None:
            if tr:
                raise Err('no such file or directory')
            par.children[nm] = Node(nm, par, False, size)
            add(par, size)
        elif node.children is not None:
            raise Err('is a directory')
        else:
            d = size - node.tot
            node.tot = size
            add(node.parent, d)
    elif cmd == 'rm':
        node = resolve(args[0], False)[0]
        if node.children is not None:
            if not opt:
                raise Err('is a directory')
            if is_ancestor_or_self(node, cwd):
                raise Err('busy')
        par = node.parent
        del par.children[node.name]
        add(par, -node.tot)
    elif cmd == 'mv' or cmd == 'cp':
        src = resolve(args[0], False)[0]
        if cmd == 'cp' and not opt and src.children is not None:
            raise Err('is a directory')
        node, par, nm, tr = resolve(args[1], True)
        if node is None:
            if tr:
                raise Err('no such file or directory')
            T, N = par, nm
        elif node.children is not None:
            T, N = node, src.name
        else:
            T, N = node.parent, node.name
        if src.children is not None and is_ancestor_or_self(src, T):
            raise Err('into own subtree')
        ex = T.children.get(N)
        if ex is not None:
            if ex is src:
                return
            if ex.children is not None or src.children is not None:
                raise Err('already exists')
            del T.children[N]
            add(T, -ex.tot)
        if cmd == 'mv':
            op = src.parent
            del op.children[src.name]
            add(op, -src.tot)
            src.name = N
            src.parent = T
            T.children[N] = src
            add(T, src.tot)
        else:
            nn = copy(src, N, T)
            T.children[N] = nn
            add(T, nn.tot)
    elif cmd == 'ls':
        node = resolve(args[0] if args else '.', False)[0]
        if node.children is None:
            out.append('%s %d' % (node.name, node.tot))
        else:
            ch = node.children
            for k in sorted(ch):
                c = ch[k]
                if c.children is None:
                    out.append('%s %d' % (k, c.tot))
                else:
                    out.append(k + '/')
    elif cmd == 'du':
        node = resolve(args[0] if args else '.', False)[0]
        out.append(str(node.tot))
    elif cmd == 'find':
        node = resolve(args[0] if args else '.', False)[0]
        base = abspath(node)
        if base == '/':
            base = ''
        stack = [(node, base)]
        while stack:
            nd, b = stack.pop()
            if nd.children is None:
                out.append(b)
            else:
                out.append(b + '/' if b else '/')
                ch = nd.children
                for k in sorted(ch, reverse=True):
                    stack.append((ch[k], b + '/' + k))

def main():
    data = sys.stdin.read().split('\n')
    for line in data:
        toks = [t for t in splitter.split(line) if t]
        if not toks:
            continue
        cmd = toks[0]
        if cmd not in COUNTS:
            out.append('error: %s: unknown command' % cmd)
            continue
        try:
            run(cmd, toks[1:])
        except Err as e:
            out.append('error: %s: %s' % (cmd, e.args[0]))
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

sys.setrecursionlimit(10000)
main()
```