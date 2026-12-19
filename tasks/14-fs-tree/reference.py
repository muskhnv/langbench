from __future__ import annotations

import re
import sys

NAME = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]{0,31}")
SIZE = re.compile(r"[0-9]{1,10}")
# command -> (option or None, allowed argument counts after removing the option, index of SIZE or None)
SPEC = {
    "pwd": (None, (0,), None),
    "cd": (None, (1,), None),
    "mkdir": ("-p", (1,), None),
    "touch": (None, (2,), 1),
    "rm": ("-r", (1,), None),
    "mv": (None, (2,), None),
    "cp": ("-r", (2,), None),
    "ls": (None, (0, 1), None),
    "du": (None, (0, 1), None),
    "find": (None, (0, 1), None),
}


class Err(Exception):
    pass


class Node:
    __slots__ = ("name", "parent", "children", "size")

    def __init__(self, name: str, parent: Node | None, is_dir: bool, size: int = 0):
        self.name = name
        self.parent = parent
        self.children: dict[str, Node] | None = {} if is_dir else None
        self.size = size


def is_dir(n: Node) -> bool:
    return n.children is not None


def valid_path(p: str) -> bool:
    return all(c in ("", ".", "..") or NAME.fullmatch(c) for c in p.split("/"))


def components(p: str) -> list[str]:
    return [c for c in p.split("/") if c]


def inside(top: Node, n: Node | None) -> bool:
    """True if n is top or a descendant of top."""
    while n is not None:
        if n is top:
            return True
        n = n.parent
    return False


def clone(src: Node, parent: Node, name: str) -> Node:
    new = Node(name, parent, is_dir(src), src.size)
    if is_dir(src):
        for cname, child in src.children.items():
            new.children[cname] = clone(child, new, cname)
    return new


def total(n: Node) -> int:
    if not is_dir(n):
        return n.size
    return sum(total(c) for c in n.children.values())


class FS:
    def __init__(self) -> None:
        self.root = Node("", None, True)
        self.cwd = self.root

    def path(self, n: Node) -> str:
        parts = []
        while n.parent is not None:
            parts.append(n.name)
            n = n.parent
        return "/" + "/".join(reversed(parts))

    def walk(self, p: str) -> tuple[Node, str | None]:
        """(entry, None) if p resolves, (parent dir, new name) if only the last name is missing."""
        cur = self.root if p.startswith("/") else self.cwd
        comps = components(p)
        for i, c in enumerate(comps):
            if not is_dir(cur):
                raise Err("not a directory")
            if c == ".":
                continue
            if c == "..":
                if cur.parent is not None:
                    cur = cur.parent
                continue
            child = cur.children.get(c)
            if child is None:
                if i == len(comps) - 1:
                    return cur, c
                raise Err("no such file or directory")
            cur = child
        if p.endswith("/") and not is_dir(cur):
            raise Err("not a directory")
        return cur, None

    def lookup(self, p: str) -> Node:
        node, new = self.walk(p)
        if new is not None:
            raise Err("no such file or directory")
        return node

    def lookup_new(self, p: str, slash_ok: bool = False) -> tuple[Node, str | None]:
        node, new = self.walk(p)
        if new is not None and p.endswith("/") and not slash_ok:
            raise Err("no such file or directory")
        return node, new

    # --- commands ---------------------------------------------------------

    def mkdir_p(self, p: str) -> None:
        cur = self.root if p.startswith("/") else self.cwd
        for c in components(p):
            if c == ".":
                continue
            if c == "..":
                if cur.parent is not None:
                    cur = cur.parent
                continue
            child = cur.children.get(c)
            if child is None:
                child = cur.children[c] = Node(c, cur, True)
            elif not is_dir(child):
                raise Err("not a directory")
            cur = child

    def target(self, src_p: str, dst_p: str, copy: bool, rec: bool) -> tuple[Node, Node, str]:
        src = self.lookup(src_p)
        if copy and not rec and is_dir(src):
            raise Err("is a directory")
        dst, new = self.lookup_new(dst_p)
        if new is not None:
            tdir, tname = dst, new
        elif is_dir(dst):
            tdir, tname = dst, src.name
        else:
            tdir, tname = dst.parent, dst.name
        if is_dir(src) and inside(src, tdir):
            raise Err("into own subtree")
        return src, tdir, tname

    def transfer(self, src_p: str, dst_p: str, copy: bool, rec: bool) -> None:
        src, tdir, tname = self.target(src_p, dst_p, copy, rec)
        old = tdir.children.get(tname)
        if old is src:
            return
        if old is not None and (is_dir(old) or is_dir(src)):
            raise Err("already exists")
        if copy:
            tdir.children[tname] = clone(src, tdir, tname)
        else:
            del src.parent.children[src.name]
            src.name, src.parent = tname, tdir
            tdir.children[tname] = src

    def ls(self, p: str) -> list[str]:
        n = self.lookup(p)
        if not is_dir(n):
            return [f"{n.name} {n.size}"]
        out = []
        for name in sorted(n.children):
            c = n.children[name]
            out.append(name + "/" if is_dir(c) else f"{name} {c.size}")
        return out

    def find(self, p: str) -> list[str]:
        n = self.lookup(p)
        out: list[str] = []

        def rec(node: Node, path: str) -> None:
            if not is_dir(node):
                out.append(path)
                return
            prefix = path if path == "/" else path + "/"
            out.append(prefix)
            for name in sorted(node.children):
                rec(node.children[name], prefix + name)

        rec(n, self.path(n))
        return out

    def run(self, cmd: str, args: list[str]) -> list[str]:
        if cmd not in SPEC:
            raise Err("unknown command")
        opt_name, counts, size_at = SPEC[cmd]
        opt = False
        if opt_name is not None and args and args[0] == opt_name:
            opt, args = True, args[1:]
        if len(args) not in counts:
            raise Err("usage")
        for i, a in enumerate(args):
            if i == size_at:
                if not SIZE.fullmatch(a) or int(a) > 10**9:
                    raise Err("invalid size")
            elif not valid_path(a):
                raise Err("invalid path")
        p = args[0] if args else "."
        if cmd == "pwd":
            return [self.path(self.cwd)]
        if cmd == "cd":
            n = self.lookup(p)
            if not is_dir(n):
                raise Err("not a directory")
            self.cwd = n
        elif cmd == "mkdir":
            if opt:
                self.mkdir_p(p)
            else:
                d, new = self.lookup_new(p, slash_ok=True)
                if new is None:
                    raise Err("already exists")
                d.children[new] = Node(new, d, True)
        elif cmd == "touch":
            n, new = self.lookup_new(p)
            if new is not None:
                n.children[new] = Node(new, n, False, int(args[1]))
            elif is_dir(n):
                raise Err("is a directory")
            else:
                n.size = int(args[1])
        elif cmd == "rm":
            n = self.lookup(p)
            if is_dir(n):
                if not opt:
                    raise Err("is a directory")
                if inside(n, self.cwd):
                    raise Err("busy")
            del n.parent.children[n.name]
        elif cmd in ("mv", "cp"):
            self.transfer(args[0], args[1], cmd == "cp", opt)
        elif cmd == "ls":
            return self.ls(p)
        elif cmd == "du":
            return [str(total(self.lookup(p)))]
        elif cmd == "find":
            return self.find(p)
        return []

    def execute(self, line: str) -> list[str]:
        parts = line.split()
        if not parts:
            return []
        try:
            return self.run(parts[0], parts[1:])
        except Err as e:
            return [f"error: {parts[0]}: {e}"]


def solve(data: str) -> str:
    fs = FS()
    out: list[str] = []
    for line in data.split("\n"):
        out.extend(fs.execute(line))
    return "".join(s + "\n" for s in out)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
