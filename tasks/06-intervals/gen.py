import random

E18 = 10**18


def rand_ivs(r: random.Random, n: int, lo: int, hi: int, maxlen: int) -> str:
    lines = []
    for _ in range(n):
        l = r.randint(lo, hi - 1)
        rr = min(hi, l + r.randint(1, maxlen))
        lines.append(f"{l} {rr}")
    return f"{n}\n" + "".join(ln + "\n" for ln in lines)


def cases() -> list[str]:
    r = random.Random(606)
    cs = [
        "0\n",
        "1\n-5 5\n",
        "3\n1 2\n2 3\n3 4\n",
        "3\n5 6\n1 2\n3 4\n",
        "4\n1 10\n2 3\n4 5\n0 1\n",
        "2\n1 5\n1 5\n",
        f"2\n{-E18} 0\n0 {E18}\n",
        f"3\n{-E18} {-E18 + 1}\n{E18 - 1} {E18}\n{-E18} {E18}\n",
        f"2\n{-E18} -1\n1 {E18}\n",
    ]
    cs.append(rand_ivs(r, 50, 0, 200, 10))
    cs.append(rand_ivs(r, 1000, -10**6, 10**6, 5000))
    cs.append(rand_ivs(r, 5000, -E18, E18, 10**15))
    cs.append(rand_ivs(r, 200000, -E18, E18, 10**13))
    cs.append(rand_ivs(r, 20000, -10**9, 10**9, 50))
    return cs
