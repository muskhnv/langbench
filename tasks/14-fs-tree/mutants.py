# Each mutant is one plausible mistake, applied as exact text replacements to reference.py.
MUTANTS = [
    ("cp -r shares the children of the source (shallow copy)", [
        ("new.children[cname] = clone(child, new, cname)", "new.children[cname] = child"),
    ]),
    ("mv into a deeper part of its own subtree allowed (only SRC itself checked)", [
        ("if is_dir(src) and inside(src, tdir):", "if is_dir(src) and (tdir is src or copy and inside(src, tdir)):"),
    ]),
    ("`..` at the root is an error", [(
        '                raise Err("not a directory")\n            if c == ".":\n                continue\n'
        '            if c == "..":\n                if cur.parent is not None:\n                    cur = cur.parent\n',
        '                raise Err("not a directory")\n            if c == ".":\n                continue\n'
        '            if c == "..":\n                if cur.parent is None:\n                    raise Err("no such file or directory")\n'
        '                cur = cur.parent\n',
    )]),
    ("working directory kept as a path string (does not follow mv)", [(
        "            del src.parent.children[src.name]\n            src.name, src.parent = tname, tdir\n"
        "            tdir.children[tname] = src\n",
        "            old_cwd = self.path(self.cwd)\n"
        "            del src.parent.children[src.name]\n            src.name, src.parent = tname, tdir\n"
        "            tdir.children[tname] = src\n"
        "            try:\n                self.cwd = self.lookup(old_cwd)\n            except Err:\n                self.cwd = self.root\n",
    )]),
    ("du total wraps at 32 bits", [
        ('return [str(total(self.lookup(p)))]', 'return [str(total(self.lookup(p)) % 2**32)]'),
    ]),
    ("ls sorts by the printed text (`a/` after `a.b`)", [
        ("for name in sorted(n.children):\n            c = n.children[name]",
         "for name in sorted(n.children, key=lambda k: k + '/' if is_dir(n.children[k]) else k):\n            c = n.children[name]"),
    ]),
    ("find output sorted as plain strings instead of preorder", [
        ("rec(n, self.path(n))\n        return out", "rec(n, self.path(n))\n        return sorted(out)"),
    ]),
    ("mv/cp resolve DST before SRC", [(
        "        src = self.lookup(src_p)\n        if copy and not rec and is_dir(src):\n            raise Err(\"is a directory\")\n"
        "        dst, new = self.lookup_new(dst_p)\n",
        "        dst, new = self.lookup_new(dst_p)\n"
        "        src = self.lookup(src_p)\n        if copy and not rec and is_dir(src):\n            raise Err(\"is a directory\")\n",
    )]),
    ("trailing slash on a file ignored", [
        ('if p.endswith("/") and not is_dir(cur):', "if False:"),
    ]),
    ("rm -r busy only for the working directory itself, not its ancestors", [
        ("if inside(n, self.cwd):", "if n is self.cwd:"),
    ]),
    ("`..` resolved textually (missing/.. and file/.. succeed)", [(
        "        comps = components(p)\n        for i, c in enumerate(comps):",
        "        comps = []\n        for c in components(p):\n"
        "            if c == \"..\" and comps and comps[-1] != \"..\":\n                comps.pop()\n"
        "            elif c != \".\":\n                comps.append(c)\n"
        "        for i, c in enumerate(comps):",
    )]),
    ("mv/cp never overwrite an existing file", [
        ("if old is not None and (is_dir(old) or is_dir(src)):", "if old is not None:"),
    ]),
]
