```python
import sys
import re


class Node:
    __slots__ = ('name', 'parent', 'is_dir', 'size', 'children')

    def __init__(self, name, parent, is_dir, size=0):
        self.name = name
        self.parent = parent
        self.is_dir = is_dir
        self.size = size
        self.children = {} if is_dir else None


class Err(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


root = Node('', None, True)
root.parent = root
cwd = root

NAME_RE = re.compile(r'[A-Za-z0-9._-]{1,32}')
SIZE_RE = re.compile(r'[0-9]{1,10}')
KNOWN = {'pwd', 'cd', 'mkdir', 'touch', 'rm', 'mv', 'cp', 'ls', 'du', 'find'}
USAGE = {
    'pwd': (0,), 'cd': (1,), 'mkdir': (1,), 'touch': (2,), 'rm': (1,),
    'mv': (2,), 'cp': (2,), 'ls': (0, 1), 'du': (0, 1), 'find': (0, 1),
}


def valid_name(s):
    return NAME_RE.fullmatch(s) is not None and s[0] != '-' and s not in ('.', '..')


def valid_path(p):
    for c in p.split('/'):
        if c == '':
            continue
        if c in ('.', '..'):
            continue
        if not valid_name(c):
            return False
    return True


def resolve(p, allow_new=False):
    cur = root if p.startswith('/') else cwd
    parts = [c for c in p.split('/') if c]
    trailing = p.endswith('/')
    n = len(parts)
    for i, c in enumerate(parts):
        if not cur.is_dir:
            raise Err('not a directory')
        if c == '.':
            continue
        if c == '..':
            cur = cur.parent
            continue
        child = cur.children.get(c)
        if child is None:
            if allow_new and i == n - 1:
                return ('new', cur, c, trailing)
            raise Err('no such file or directory')
        cur = child
    if trailing and not cur.is_dir:
        raise Err('not a directory')
    return ('exist', cur)


def resolve_target(p, is_mkdir=False):
    r = resolve(p, True)
    if r[0] == 'new' and r[3] and not is_mkdir:
        raise Err('no such file or directory')
    return r


def key_of(node):
    names = []
    while node is not root:
        names.append(node.name)
        node = node.parent
    return ''.join('/' + n for n in reversed(names))


def is_within(t, s):
    x = t
    while True:
        if x is s:
            return True
        if x is root:
            return False
        x = x.parent


def copy_tree(node, name, parent):
    new = Node(name, parent, node.is_dir, node.size)
    if node.is_dir:
        for cname, ch in node.children.items():
            new.children[cname] = copy_tree(ch, cname, new)
    return new


def parse_size(s):
    if SIZE_RE.fullmatch(s) is None:
        raise Err('invalid size')
    v = int(s)
    if v > 1000000000:
        raise Err('invalid size')
    return v


def remove_node(node):
    del node.parent.children[node.name]


def execute(name, args, out):
    global cwd
    if name not in KNOWN:
        raise Err('unknown command')
    opt = None
    if name == 'mkdir' and args and args[0] == '-p':
        opt = 'p'
        args = args[1:]
    if name in ('rm', 'cp') and args and args[0] == '-r':
        opt = 'r'
        args = args[1:]
    if len(args) not in USAGE[name]:
        raise Err('usage')

    size = None
    if name == 'touch':
        if not valid_path(args[0]):
            raise Err('invalid path')
        size = parse_size(args[1])
    else:
        for a in args:
            if not valid_path(a):
                raise Err('invalid path')

    if name == 'pwd':
        out.append(key_of(cwd) or '/')

    elif name == 'cd':
        node = resolve(args[0])[1]
        if not node.is_dir:
            raise Err('not a directory')
        cwd = node

    elif name == 'mkdir':
        if opt == 'p':
            cur = root if args[0].startswith('/') else cwd
            parts = [c for c in args[0].split('/') if c]
            for c in parts:
                if not cur.is_dir:
                    raise Err('not a directory')
                if c == '.':
                    continue
                if c == '..':
                    cur = cur.parent
                    continue
                ch = cur.children.get(c)
                if ch is None:
                    ch = Node(c, cur, True)
                    cur.children[c] = ch
                elif not ch.is_dir:
                    raise Err('not a directory')
                cur = ch
        else:
            r = resolve_target(args[0], is_mkdir=True)
            if r[0] == 'exist':
                raise Err('already exists')
            _, par, nm, _ = r
            par.children[nm] = Node(nm, par, True)

    elif name == 'touch':
        r = resolve_target(args[0])
        if r[0] == 'exist':
            node = r[1]
            if node.is_dir:
                raise Err('is a directory')
            node.size = size
        else:
            _, par, nm, _ = r
            par.children[nm] = Node(nm, par, False, size)

    elif name == 'rm':
        node = resolve(args[0])[1]
        if opt == 'r':
            if node.is_dir:
                if is_within(cwd, node):
                    raise Err('busy')
            remove_node(node)
        else:
            if node.is_dir:
                raise Err('is a directory')
            remove_node(node)

    elif name in ('mv', 'cp'):
        src = resolve(args[0])[1]
        if name == 'cp' and opt != 'r' and src.is_dir:
            raise Err('is a directory')
        r = resolve_target(args[1])
        if r[0] == 'exist':
            d = r[1]
            if d.is_dir:
                T = d
                N = src.name
            else:
                T = d.parent
                N = d.name
        else:
            _, T, N, _ = r
        if src.is_dir and is_within(T, src):
            raise Err('into own subtree')
        E = T.children.get(N)
        if E is not None:
            if E is src:
                return
            if E.is_dir or src.is_dir:
                raise Err('already exists')
        if name == 'mv':
            remove_node(src)
            src.name = N
            src.parent = T
            T.children[N] = src
        else:
            clone = copy_tree(src, N, T)
            T.children[N] = clone

    elif name == 'ls':
        node = resolve(args[0] if args else '.')[1]
        if node.is_dir:
            for nm in sorted(node.children):
                ch = node.children[nm]
                if ch.is_dir:
                    out.append(nm + '/')
                else:
                    out.append(f'{nm} {ch.size}')
        else:
            out.append(f'{node.name} {node.size}')

    elif name == 'du':
        node = resolve(args[0] if args else '.')[1]
        total = 0
        stack = [node]
        while stack:
            x = stack.pop()
            if x.is_dir:
                stack.extend(x.children.values())
            else:
                total += x.size
        out.append(str(total))

    elif name == 'find':
        node = resolve(args[0] if args else '.')[1]
        base = key_of(node)
        stack = [(node, base)]
        while stack:
            x, key = stack.pop()
            if x.is_dir and x is not root:
                out.append(key + '/')
            else:
                out.append(key or '/')
            if x.is_dir:
                for nm in sorted(x.children, reverse=True):
                    stack.append((x.children[nm], key + '/' + nm))


def main():
    out = []
    data = sys.stdin.read().split('\n')
    for line in data:
        toks = line.split()
        if not toks:
            continue
        try:
            execute(toks[0], toks[1:], out)
        except Err as e:
            out.append(f'error: {toks[0]}: {e.reason}')
    if out:
        sys.stdout.write('\n'.join(out) + '\n')


main()
sys.exit(0)
```