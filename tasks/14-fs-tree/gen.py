import importlib.util
import random
from pathlib import Path


def _load_reference():
    spec = importlib.util.spec_from_file_location("fs_tree_ref_for_gen", Path(__file__).with_name("reference.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load_reference()
MAX_DEPTH = 100

HANDWRITTEN = [
    # path normalization, `..` at the root, `...` is a name
    """mkdir a
mkdir a/b
cd //a///b/
pwd
cd ./../.
pwd
cd ../../../..
pwd
cd /../../a/./b/../b
pwd
cd /
cd ...
mkdir ...
cd ...
pwd
cd ..
ls
ls ..
cd /..
pwd
""",
    # `..` at the root in every command
    """cd ..
pwd
mkdir -p ../../a/../../b
touch /../../c 4
ls ..
find ../..
du /..
mv /../c ../../a
cd ../a/..
pwd
find
""",
    # names: allowed characters, length 32 vs 33, leading `-`
    """mkdir abcdefghijklmnopqrstuvwxyz012345
mkdir abcdefghijklmnopqrstuvwxyz0123456
mkdir -x
mkdir x-
mkdir a-b
mkdir .h
mkdir a_B.9
mkdir a*b
mkdir a/-b
touch a!b 1
touch x-/-y 1
cd -
cd ~
mkdir ok/
touch ok/A_.-z 3
ls
ls ok
""",
    # trailing slashes
    """touch f 3
mkdir d
cd f
cd f/
ls f/
ls f
rm f/
touch f/ 4
touch g/ 4
mkdir e/
mkdir f/
mkdir d/
mkdir f
mv f x/
mv f d/
mv d/f/ .
cp d/ d2/
cp -r d/ d2/
cp -r d/ d2
find
cd d/f/..
cd missing/..
cd d/./
pwd
du f/
du /d/f/
du /d/f
du d/f
""",
    # mkdir and mkdir -p, partial creation before an error
    """touch f 1
mkdir -p x/y/z
mkdir -p x/y/z
mkdir -p x/y/z/
mkdir x/y
mkdir q/r
mkdir -p n1/n2/../n3/../../f/z
mkdir -p f
mkdir -p f/
mkdir -p /../../p/./q//
mkdir -p /
mkdir -p .
mkdir /
mkdir .
mkdir ..
mkdir x/y/z/..
find /
""",
    # touch and sizes
    """touch f 0
touch f 1000000000
du f
touch g 1000000001
touch g 0000000001
touch g 00000000001
touch g -1
touch g +1
touch g 1e3
touch g 12a
touch bad! 1x
touch / 5
touch . 5
touch f
touch f 1 2
mkdir d
touch d 4
touch d/ 4
touch d/h/i 4
touch d/h 0007
ls
ls d
du
""",
    # rm and rm -r, busy
    """mkdir -p a/b/c
touch a/f 5
rm a
rm a/f
rm a/f
cd a/b
rm -r /
rm -r .
rm -r ..
rm -r ../b
rm -r /a
rm -r ./c/..
rm -r c
rm -r c
touch g 1
rm -r g
rm -r g
rm
rm -r
rm -r a b
rm g -r
rm -rf x
rm -rf
rm -R x
cd /
rm -r a/b
find
rm -r /
rm /
""",
    # mv: rename, into a directory, over a file, errors, no-ops
    """mkdir d
touch f 1
mv f g
mv g d
mv d/g d/h
touch x 2
mv x d/h
ls d
mkdir e
mv e d/h
touch d/e 9
mv d/e .
mv d/h e
mv d e
mv e/d/. /
mv / e
mv e e
mv e e/sub
mkdir e/s
mv e e/s
mv e e/s/t
cp -r e e/s
mv e/h e/h
mv e/h e
mv e/h e/../e/./h
mv d d
mv d/ ..
mv missing e
mv e/h/ x
mv f!! e
mv e f!!
mv missing f!!
mv e
mv -r e x
find /
du /
""",
    # mv over files, file over directory, directory over file
    """mkdir -p a/b
touch a/x 1
touch y 2
mkdir b
mv y a
mv y a/x
touch y 3
mv y a/x
ls a
touch b/b 4
mv b a
mv a/b b
touch c 5
mv c a/b
mkdir a/c
mv a/x a/c
mv a/c/x a/c/x
mv a/c/x .
mv x a/c/x
ls a/c
find
""",
    # the working directory follows moves of itself and its ancestors
    """mkdir -p /a/b/c
cd /a/b/c
mv /a /z
pwd
mv /z/b /q
pwd
mv . ../../w
pwd
mv .. /x
mkdir -p /m/n
mv /w /m/n
pwd
cd ..
mv w/ /
pwd
cd /w
mv /m /w
pwd
ls
mv /w/m/n /w/m/n/../..
pwd
find /
""",
    # cp -r makes an independent deep copy
    """mkdir -p src/sub/deep
touch src/f 10
touch src/sub/g 20
touch src/sub/deep/h 30
cp -r src copy
touch copy/f 11
touch copy/sub/new 5
rm copy/sub/g
mv copy/sub/deep copy/deep2
touch copy/deep2/h 31
mkdir copy/deep2/more
find src
du src
find copy
du copy
cp -r src/sub/deep src/sub/deep2
rm -r src/sub/deep
find src
cp src/f src/f2
touch src/f2 99
ls src
""",
    # cp errors, no-ops and overwrites
    """mkdir -p src/sub/deep
touch src/f 10
touch src/sub/g 20
cp src x
cp src/f
cp -r src src/sub
cp -r src src
cp -r src/sub src
cp src/f src
cp src/f src/./f
cp src/f src/sub/g
ls src/sub
mkdir copy
touch copy/f 7
cp -r src/sub copy/f
cp copy/f src/sub
cp copy/f src/sub/deep
mkdir src/sub/f2
touch src/f2 1
cp src/f2 src/sub
cp -r copy copy2/
cp -r / backup
cp -r . backup
cp -r src/sub/../sub/deep/.. src/sub/deep/new
cp missing x
cp -r missing x
cp -p src/f y
find /
""",
    # ls and find ordering is byte order of names, preorder for find
    """mkdir a
touch a.b 1
touch a-b 2
mkdir a0
touch B 3
touch _ 4
mkdir ...
touch a/x 5
touch a/y.z 6
mkdir a/y
mkdir a/Y
touch a/y/q 7
ls
find
find a
find a/x
find a/x/
ls a/x
ls a
ls a/y/
du a/
du a.b
""",
    # du needs 64 bits
    """mkdir d
touch d/a 1000000000
touch d/b 1000000000
touch d/c 1000000000
touch d/e 1000000000
touch d/f 999999999
cp -r d e
du
du d
du d/a
du /missing
mkdir empty
du empty
cp -r e d
cp -r d e
du /
""",
    # command parsing: whitespace, case, arity, options
    "\t pwd \t\n\nPWD\npwd x\ncd\ncd a b\nls a b\nmkdir -p\nmkdir -p -p\nmkdir -r x\nmkdir  \t -p  a/b\t\n"
    "cp -r\ncp -r a\nls -l\ndu -s\nfind . x\n-p\n  \t \nmkdir\tq\nmv -r a q\ncp -r -r a q\ncp a/b q\ncp -r a q\nls\nls q\nrm -r\nRM q\n",
    # error precedence between the steps
    """touch f 5
touch bad* 99999999999
touch f 99999999999
touch missing/x 9999999999
mv missing bad*
mv bad* missing
mv missing f/
mv f missing/x
mkdir d
cp d missing/x
cp -r d missing/x
mv d d/missing/x
mv d d/x
touch d/x 1
mv d d/x
mv d/x d/x/
mv f d/x/
mkdir d/x/y
mkdir -p d/x
mkdir -p d/x/y
rm d/x/..
cd d/x/..
ls d/x/.
find d/x/../..
mv d/x/.. e
cp -r d d/x
cp d/x d/x/..
cp d/x /
ls
""",
    # a 100-level chain
    "mkdir -p " + "/".join(f"n{i}" for i in range(1, 101)) + "\ncd " + "/".join(f"n{i}" for i in range(1, 101))
    + "\npwd\ntouch leaf 42\ncd " + "/".join([".."] * 99) + "\npwd\ncd " + "/".join([".."] * 150) + "\npwd\ndu\nfind /n1/n2/n3\n"
    + "mkdir -p " + "/".join(f"m{i}" for i in range(1, 51)) + "\nmv m1 " + "/".join(f"n{i}" for i in range(1, 51)) + "\n"
    + "find " + "/".join(f"n{i}" for i in range(1, 49)) + "\n",
]


def big_tree() -> str:
    """Tens of thousands of entries built with cp -r, then whole-tree queries."""
    lines = ["mkdir -p base/x/y/z", "cd base"]
    for i in range(10):
        lines.append(f"touch f{i} {999999990 + i}")
        lines.append(f"touch x/g{i} {i * 1000}")
        lines.append(f"touch x/y/h{i} 1000000000")
    lines.append("cd /")
    for i in range(9):
        lines.append(f"cp -r base tmp")
        lines.append(f"mv tmp base/c{i}")
        if i % 3 == 0:
            lines.append("du base")
    lines += ["du /", "find /base/c8/c7/c6", "ls base", "cp -r base copy", "touch copy/f0 1", "rm -r copy/c8",
              "touch copy/c7/c6/x/g1 5", "du base", "du copy", "du copy/c7/c6/x", "du base/c7/c6/x", "rm -r base/c7",
              "mv base/c8 base/c8/../moved", "find /", "du /"]
    return "".join(ln + "\n" for ln in lines)


def is_dir(n) -> bool:
    return n.children is not None


def chain(n) -> list:
    out = []
    while n is not None:
        out.append(n)
        n = n.parent
    return out[::-1]


def size(n) -> int:
    if not is_dir(n):
        return 1
    return 1 + sum(size(c) for c in n.children.values())


def height(n) -> int:
    if not is_dir(n) or not n.children:
        return 0
    return 1 + max(height(c) for c in n.children.values())


class Script:
    def __init__(self, r: random.Random, pool: list[str], cap: int, out_budget: int):
        self.r = r
        self.pool = pool
        self.cap = cap
        self.out_budget = out_budget
        self.fs = REF.FS()
        self.count = 0
        self.lines: list[str] = []

    # --- picking entries ----------------------------------------------------

    def rand_node(self, dirs_only: bool = False):
        r = self.r
        n = self.fs.root if r.random() < 0.5 else self.fs.cwd
        while r.random() < 0.25 and n.parent is not None:
            n = n.parent
        while r.random() < 0.75:
            kids = [c for c in n.children.values() if is_dir(c) or not dirs_only]
            if not kids:
                break
            n = r.choice(kids)
            if not is_dir(n):
                break
        return n

    def render(self, node, trailing: bool | None = None) -> str:
        r = self.r
        fs = self.fs
        target = chain(node)
        if r.random() < 0.45:
            start, comps, prefix = fs.root, [c.name for c in target[1:]], r.choice(["/", "/", "/", "//"])
        else:
            cw = chain(fs.cwd)
            k = 0
            while k < min(len(cw), len(target)) and cw[k] is target[k]:
                k += 1
            start, comps, prefix = fs.cwd, [".."] * (len(cw) - k) + [c.name for c in target[k:]], ""
        out = []
        cur = start
        for c in comps + [None]:
            if is_dir(cur):
                x = r.random()
                if x < 0.06:
                    out.append(".")
                elif x < 0.1 and cur.parent is None:
                    out.append("..")
                elif x < 0.14:
                    kids = [k for k in cur.children.values() if is_dir(k)]
                    if kids:
                        out += [r.choice(kids).name, ".."]
            if c is None:
                break
            out.append(c)
            cur = (cur.parent or cur) if c == ".." else cur.children[c]
        if not out and not prefix:
            out = ["."]
        s = prefix
        for i, part in enumerate(out):
            if i:
                s += "//" if r.random() < 0.04 else "/"
            s += part
        if trailing is None:
            trailing = r.random() < (0.15 if is_dir(node) else 0.03)
        if trailing and not s.endswith("/"):
            s += "/"
        return s

    def name(self) -> str:
        return self.r.choice(self.pool)

    def new_path(self, d=None, name=None, trailing: bool = False) -> str:
        d = d or self.rand_node(dirs_only=True)
        s = self.render(d, trailing=False)
        name = name or self.name()
        if s == "." and self.r.random() < 0.7:
            s = name
        elif s.endswith("/"):
            s += name
        else:
            s += "/" + name
        return s + ("/" if trailing else "")

    def any_path(self, dirs_only: bool = False) -> str:
        """Mostly an existing entry, sometimes a missing or broken path."""
        r = self.r
        x = r.random()
        if x < 0.85:
            return self.render(self.rand_node(dirs_only))
        if x < 0.93:
            return self.new_path()
        if x < 0.97:
            return self.new_path() + "/" + self.name()
        return r.choice(["bad*", "-x", "a/!", "x" * 33, "ok/../" + "y" * 33, "./a*/.."])

    def size_tok(self) -> str:
        r = self.r
        x = r.random()
        if x < 0.6:
            return str(r.randint(0, 1000))
        if x < 0.95:
            return str(r.randint(0, 10**9))
        return r.choice(["1000000001", "-5", "1e3", "00000000001", "0000000042", "x"])

    # --- commands -------------------------------------------------------------

    def depth_ok(self, src, tdir) -> bool:
        return len(chain(tdir)) + height(src) <= MAX_DEPTH

    def transfer(self, cmd: str) -> str | None:
        r = self.r
        rec = cmd == "cp -r"
        src_node = self.rand_node(dirs_only=rec and r.random() < 0.8)
        src = self.render(src_node) if r.random() < 0.95 else self.any_path()
        x = r.random()
        if x < 0.4:
            dst = self.render(self.rand_node(dirs_only=True))
        elif x < 0.6:
            dst = self.render(self.rand_node())
        elif x < 0.95:
            dst = self.new_path()
        else:
            dst = self.any_path()
        line = f"{cmd} {src} {dst}"
        try:
            s, tdir, _ = self.fs.target(src, dst, cmd != "mv", cmd != "cp")
        except REF.Err:
            return line
        if is_dir(s):
            if not self.depth_ok(s, tdir):
                return None
            if cmd != "mv":
                n = size(s)
                if self.count + n > self.cap:
                    return None
                self.count += n
        return line

    def query(self, cmd: str) -> str | None:
        bare = self.r.random() < 0.15
        node = self.fs.cwd if bare else self.rand_node(dirs_only=self.r.random() < 0.7)
        if cmd == "find" and size(node) > self.out_budget:
            return None
        return cmd if bare else f"{cmd} {self.render(node)}"

    def command(self) -> str | None:
        r = self.r
        x = r.random()
        if self.count > self.cap and r.random() < 0.5:
            x = 0.47
        if x < 0.09:
            return "mkdir " + (self.new_path(trailing=r.random() < 0.1) if r.random() < 0.85 else self.any_path())
        if x < 0.14:
            d = self.rand_node(dirs_only=True)
            k = r.randint(1, 4)
            if len(chain(d)) + k > MAX_DEPTH:
                return None
            self.count += k
            return "mkdir -p " + self.new_path(d, "/".join(self.name() for _ in range(k)), r.random() < 0.1)
        if x < 0.28:
            self.count += 1
            p = self.new_path() if r.random() < 0.6 else self.any_path()
            return f"touch {p} {self.size_tok()}"
        if x < 0.35:
            return "cd " + (self.render(self.rand_node(dirs_only=True)) if r.random() < 0.85 else self.any_path())
        if x < 0.38:
            return "pwd"
        if x < 0.43:
            return "rm " + self.any_path()
        if x < 0.49:
            return "rm -r " + self.any_path()
        if x < 0.61:
            return self.transfer("mv")
        if x < 0.65:
            return self.transfer("cp")
        if x < 0.71:
            return self.transfer("cp -r")
        if x < 0.79:
            return self.query("ls")
        if x < 0.84:
            return self.query("du")
        if x < 0.87:
            return self.query("find")
        return r.choice([
            "pwd extra", "cd", "ls a b", "mkdir", "mkdir -p", "touch x", f"touch {self.name()} 1 2", "rm",
            f"mv {self.name()}", "cp -r", f"cp -x {self.name()} {self.name()}", f"Mkdir {self.name()}", "tree",
            f"rm -r -r", f"touch {self.name()} {r.choice(['-1', '1e3', '12345678901', '1000000001'])}",
            f"mkdir {self.name()}/{'q' * 33}", f"ls {self.name()}!", "cd -", f"rm -f {self.name()}",
        ])

    def emit(self, line: str) -> None:
        self.lines.append(line)
        out = self.fs.execute(line)
        self.out_budget -= len(out)

    def build(self, n: int) -> str:
        while len(self.lines) < n:
            if len(self.lines) % 64 == 0:
                self.count = size(self.fs.root) - 1
            line = self.command()
            if line is not None:
                self.emit(line)
            elif self.r.random() < 0.3:
                self.emit("pwd")
        self.emit("pwd")
        if size(self.fs.root) <= self.out_budget:
            self.emit("find /")
        self.emit("du /")
        return "".join(ln + "\n" for ln in self.lines)


def cases() -> list[str]:
    r = random.Random(1414)
    cs = list(HANDWRITTEN)
    base = ["a", "b", "c", "a.b", "a-b", "a0", "B", "_x", "...", ".h", "z9", "a_"]
    for n, k, cap, budget in [(25, 6, 200, 1000), (60, 8, 300, 1000), (200, 10, 500, 2000), (1000, 14, 1500, 5000),
                              (4000, 20, 3000, 10000), (12000, 30, 4000, 15000), (20000, 40, 6000, 20000)]:
        pool = base[:k] + ["".join(r.choice("abcxyz019._-") for _ in range(r.randint(1, 8))).lstrip("-") or "q"
                           for _ in range(max(0, k - len(base)))]
        cs.append(Script(r, pool, cap, budget).build(n))
    cs.append(big_tree())
    return cs
