import random
import string

TEXT_CHARS = string.ascii_letters + string.digits + "   .;:-_/'!?"


def enc(r: random.Random, v: str) -> str:
    must = any(ch in v for ch in ',"\n')
    if must or r.random() < 0.15:
        return '"' + v.replace('"', '""') + '"'
    return v


def value(r: random.Random, kind: str) -> str:
    if r.random() < 0.15:
        return ""
    if kind.startswith("mixed:") and r.random() < 0.03:
        return kind[6:]  # one integer-looking intruder per column, e.g. "+5" or "1.0"
    if kind == "int" or (kind.startswith("mixed") and r.random() < 0.9):
        v = str(r.randint(-10**12, 10**12) if r.random() < 0.3 else r.randint(-50, 500))
        if r.random() < 0.05:
            v = v.replace("-", "-0") if v.startswith("-") else "00" + v
        return v
    if kind == "empty":
        return ""
    s = "".join(r.choice(TEXT_CHARS) for _ in range(r.randint(1, 20)))
    if r.random() < 0.1:
        s += r.choice([",", '"', "\n", '""', ', "x"'])
    return s


def table(r: random.Random, rows: int, cols: int, trailing_newline: bool = True) -> str:
    kinds = [r.choice(["int", "int", "text", "mixed", "empty"]) for _ in range(cols)]
    kinds = [("mixed:" + r.choice(["+5", "1.0", "-", "1e3", " 7", "7 ", "--1", "0x1"])) if k == "mixed" else k for k in kinds]
    names = []
    for c in range(cols):
        nm = "".join(r.choice(string.ascii_lowercase) for _ in range(r.randint(1, 8)))
        if r.random() < 0.15:
            nm += r.choice([", x", ' "q"', " col"])
        names.append(nm)
    lines = [",".join(enc(r, n) for n in names)]
    for _ in range(rows):
        lines.append(",".join(enc(r, value(r, k)) for k in kinds))
    return "\n".join(lines) + ("\n" if trailing_newline else "")


def cases() -> list[str]:
    r = random.Random(808)
    cs = [
        "a,b\n",
        "a,b",
        "a,b\n,\n,\n",
        'a,b\n"",""\n1,2',
        'x,y\n-0,+5\n007,1.0\n-,-1\n',
        '"h,1","h""2"\n"a\nb",3\n"",4\n',
        "a,b,c\n1,2,\n3,,\n,,x",
        "n,m\n1000000000000,-1000000000000\n1000000000000,-1000000000000\n",
        "a,b,c\n1,2,3\n+5,1.0,-0\n7,8,-00\n",
        "a,b\n1,2\n3,",
        'a,b\n1,\n"2",',
        "p,q\n-0,1\n0,-1\n",
    ]
    for rows, cols, tn in [(10, 3, True), (100, 5, False), (2000, 8, True), (40000, 6, True), (60000, 12, False)]:
        cs.append(table(r, rows, cols, tn))
    return cs
