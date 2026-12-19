```python
import sys
import re


class Entry:
    __slots__ = ('name', 'parent', 'is_dir', 'size', 'children')

    def __init__(self, name, parent, is_dir, size=0):
        self.name = name
        self.parent = parent
        self.is_dir = is_dir
        self.size = size
        self.children = {} if is_dir else None


class CmdError(Exception):
    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


ROOT = Entry('', None, True)
ROOT.parent = ROOT
CWD = ROOT
out = []

NAME_RE = re.compile(r'[A-Za-z0-9._-]{1,32}\Z')
SIZE_RE = re.compile(r'[0-9]{1,10}\Z')

CMDS = {'pwd', 'cd', 'mkdir', 'touch', 'rm', 'mv', 'cp', 'ls', 'du', 'find'}
ARITY = {
    'pwd': (0, 0), 'cd': (1, 1), 'mkdir': (1, 1), 'touch': (2, 2),
    'rm': (1, 1), 'mv': (2, 2), 'cp': (2, 2),
    'ls': (0, 1), 'du': (0, 1), 'find': (0, 1),
}
OPTS = {'mkdir': '-p', 'rm': '-r', 'cp': '-r'}


def valid_path(p):
    for c in p.split('/'):
        if c == '' or c == '.' or c == '..':
            continue
        if NAME_RE.match(c) is None or c[0] == '-':
            return False
    return True


def abspath(e):
    if e is ROOT:
        return '/'
    parts = []
    while e is not ROOT:
        parts.append(e.name)
        e = e.parent
    return '/' + '/'.join(reversed(parts))


def resolve(path, allow_new):
    # returns (entry, None, None, trailing) for existing,
    # or (None, parent, name, trailing) for a new path
    absolute = path.startswith('/')
    comps = [c for c in path.split('/') if c]
    trailing = path.endswith('/')
    cur = ROOT if absolute else CWD
    n = len(comps)
    for i, c in enumerate(comps):
        if not cur.is_dir:
            raise CmdError('not a directory')
        if c == '.':
            continue
        if c == '..':
            cur = cur.parent
            continue
        ch = cur.children.get(c)
        if ch is None:
            if i == n - 1 and allow_new:
                return (None, cur, c, trailing)
            raise CmdError('no such file or directory')
        cur = ch
    if trailing and not cur.is_dir:
        raise CmdError('not a directory')
    return (cur, None, None, trailing)


def resolve_existing(path):
    e, _, _, _ = resolve(path, False)
    return e


def is_within(t, s):
    x = t
    while True:
        if x is s:
            return True
        if x is ROOT:
            return False
        x = x.parent


def is_busy(e):
    x = CWD
    while True:
        if x is e:
            return True
        if x is ROOT:
            return False
        x = x.parent


def mkdirp(path):
    absolute = path.startswith('/')
    comps = [c for c in path.split('/') if c]
    cur = ROOT if absolute else CWD
    for c in comps:
        if not cur.is_dir:
            raise CmdError('not a directory')
        if c == '.':
            continue
        if c == '..':
            cur = cur.parent
            continue
        ch = cur.children.get(c)
        if ch is None:
            ch = Entry(c, cur, True)
            cur.children[c] = ch
        cur = ch
    if not cur.is_dir:
        raise CmdError('not a directory')


def deep_copy(s, parent, name):
    c = Entry(name, parent, s.is_dir, s.size)
    if s.is_dir:
        for k, ch in s.children.items():
            c.children[k] = deep_copy(ch, c, k)
    return c


def resolve_dst(dst, s):
    e, p, nm, tr = resolve(dst, True)
    if e is None:
        if tr:
            raise CmdError('no such file or directory')
        return p, nm
    if e.is_dir:
        return e, s.name
    return e.parent, e.name


def do_mv(src, dst):
    s = resolve_existing(src)
    T, N = resolve_dst(dst, s)
    if s.is_dir and is_within(T, s):
        raise CmdError('into own subtree')
    E = T.children.get(N)
    if E is s:
        return
    if E is not None:
        if E.is_dir or s.is_dir:
            raise CmdError('already exists')
        del T.children[N]
    del s.parent.children[s.name]
    s.name = N
    s.parent = T
    T.children[N] = s


def do_cp(opt, src, dst):
    s = resolve_existing(src)
    if s.is_dir and opt != '-r':
        raise CmdError('is a directory')
    T, N = resolve_dst(dst, s)
    if s.is_dir and is_within(T, s):
        raise CmdError('into own subtree')
    E = T.children.get(N)
    if E is s:
        return
    if E is not None:
        if E.is_dir or s.is_dir:
            raise CmdError('already exists')
        del T.children[N]
    T.children[N] = deep_copy(s, T, N)


def execute(tokens):
    global CWD
    name = tokens[0]
    if name not in CMDS:
        out.append(f"error: {name}: unknown command")
        return
    args = tokens[1:]
    opt = None
    oname = OPTS.get(name)
    if oname is not None and args and args[0] == oname:
        opt = oname
        args = args[1:]
    lo, hi = ARITY[name]
    if not (lo <= len(args) <= hi):
        out.append(f"error: {name}: usage")
        return
    try:
        # validation of arguments, left to right
        if name in ('cd', 'mkdir', 'rm', 'ls', 'du', 'find'):
            for a in args:
                if not valid_path(a):
                    raise CmdError('invalid path')
        elif name == 'touch':
            if not valid_path(args[0]):
                raise CmdError('invalid path')
            if not (SIZE_RE.match(args[1]) and int(args[1]) <= 10 ** 9):
                raise CmdError('invalid size')
        elif name in ('mv', 'cp'):
            for a in args:
                if not valid_path(a):
                    raise CmdError('invalid path')

        if name == 'pwd':
            out.append(abspath(CWD))
        elif name == 'cd':
            e = resolve_existing(args[0])
            if not e.is_dir:
                raise CmdError('not a directory')
            CWD = e
        elif name == 'mkdir':
            if opt == '-p':
                mkdirp(args[0])
            else:
                e, p, nm, tr = resolve(args[0], True)
                if e is not None:
                    raise CmdError('already exists')
                p.children[nm] = Entry(nm, p, True)
        elif name == 'touch':
            size = int(args[1])
            e, p, nm, tr = resolve(args[0], True)
            if e is None:
                if tr:
                    raise CmdError('no such file or directory')
                p.children[nm] = Entry(nm, p, False, size)
            elif e.is_dir:
                raise CmdError('is a directory')
            else:
                e.size = size
        elif name == 'rm':
            e = resolve_existing(args[0])
            if e.is_dir:
                if opt == '-r':
                    if is_busy(e):
                        raise CmdError('busy')
                    del e.parent.children[e.name]
                else:
                    raise CmdError('is a directory')
            else:
                del e.parent.children[e.name]
        elif name == 'mv':
            do_mv(args[0], args[1])
        elif name == 'cp':
            do_cp(opt, args[0], args[1])
        elif name == 'ls':
            e = resolve_existing(args[0] if args else '.')
            if e.is_dir:
                for k in sorted(e.children):
                    ch = e.children[k]
                    if ch.is_dir:
                        out.append(k + '/')
                    else:
                        out.append(f"{k} {ch.size}")
            else:
                out.append(f"{e.name} {e.size}")
        elif name == 'du':
            e = resolve_existing(args[0] if args else '.')
            total = 0
            stack = [e]
            while stack:
                x = stack.pop()
                if x.is_dir:
                    stack.extend(x.children.values())
                else:
                    total += x.size
            out.append(str(total))
        elif name == 'find':
            e = resolve_existing(args[0] if args else '.')
            p = abspath(e)
            stack = [(e, p)]
            while stack:
                x, xp = stack.pop()
                if x.is_dir and x is not ROOT:
                    out.append(xp + '/')
                else:
                    out.append(xp)
                if x.is_dir:
                    base = '' if x is ROOT else xp
                    for k in sorted(x.children, reverse=True):
                        stack.append((x.children[k], base + '/' + k))
    except CmdError as ex:
        out.append(f"error: {name}: {ex.msg}")


def main():
    data = sys.stdin.read()
    for line in data.split('\n'):
        line = line.rstrip('\r')
        tokens = [t for t in re.split(r'[ \t]+', line) if t]
        if not tokens:
            continue
        execute(tokens)
    if out:
        sys.stdout.write('\n'.join(out) + '\n')


main()
sys.exit(0)
```