import random


def grid(r: random.Random, h: int, w: int, density: float, corners: bool = False) -> str:
    cells = [["#" if r.random() < density else "." for _ in range(w)] for _ in range(h)]
    if corners:
        s, e = (0, 0), (h - 1, w - 1)
    else:
        s = (r.randrange(h), r.randrange(w))
        e = s
        while e == s:
            e = (r.randrange(h), r.randrange(w))
    cells[s[0]][s[1]] = "S"
    cells[e[0]][e[1]] = "E"
    return f"{h} {w}\n" + "".join("".join(row) + "\n" for row in cells)


def cases() -> list[str]:
    r = random.Random(404)
    cs = [
        "1 2\nSE\n",
        "1 3\nS#E\n",
        "2 2\nS.\n.E\n",
        "3 3\nS#.\n##.\n..E\n",
        "1 5\nE...S\n",
        grid(r, 2, 2, 0.0, corners=True),
        grid(r, 20, 20, 0.0, corners=True),  # count fits in 64 bits
        grid(r, 40, 40, 0.0, corners=True),  # count overflows 64 bits: needs modulo during the sum
        grid(r, 300, 300, 0.0, corners=True),
    ]
    for h, w, d in [(5, 7, 0.2), (10, 10, 0.3), (30, 50, 0.25), (50, 30, 0.4), (100, 100, 0.2), (200, 250, 0.3), (1000, 1000, 0.25)]:
        cs.append(grid(r, h, w, d))
    cs.append(grid(r, 500, 500, 0.1, corners=True))
    return cs
