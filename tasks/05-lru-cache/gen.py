import random

I64_MIN, I64_MAX = -(2**63), 2**63 - 1


def ops(r: random.Random, cap: int, q: int, keyspace: list[int], big_values: bool, put: float = 0.55) -> str:
    lines = []
    for _ in range(q):
        k = r.choice(keyspace)
        if r.random() < put:
            v = r.randint(I64_MIN, I64_MAX) if big_values else r.randint(-1000, 1000)
            lines.append(f"PUT {k} {v}")
        else:
            lines.append(f"GET {k}")
    return f"{cap} {q}\n" + "".join(ln + "\n" for ln in lines)


def cases() -> list[str]:
    r = random.Random(505)
    cs = [
        "1 0\n",
        "3 2\nGET 5\nGET -5\n",
        "1 5\nPUT 1 1\nPUT 2 2\nGET 1\nGET 2\nPUT 2 3\n",
        "2 6\nPUT -1 -1\nGET -1\nPUT -9223372036854775808 9223372036854775807\nGET -9223372036854775808\nPUT 0 0\nGET -1\n",
        "3 7\nPUT 1 1\nPUT 2 2\nPUT 3 3\nGET 1\nPUT 4 4\nPUT 5 5\nGET 3\n",
    ]
    cs.append(ops(r, 5, 100, list(range(-3, 12)), False))
    cs.append(ops(r, 50, 2000, list(range(120)), True))
    cs.append(ops(r, 1000, 20000, [r.randint(I64_MIN, I64_MAX) for _ in range(3000)], True))
    cs.append(ops(r, 100000, 100000, [r.randint(-10**18, 10**18) for _ in range(150000)], True))
    # cache stays near 200 000 entries: a linear scan per operation is too slow in every language
    cs.append(ops(r, 200000, 500000, list(range(800000)), False, put=0.8))
    # mid-size cache, constant evictions over a huge key space: punishes hash maps that degrade under
    # many deletions (e.g. tombstones that are never cleaned up)
    cs.append(ops(r, 20000, 500000, [r.randint(-10**18, 10**18) for _ in range(2000000)], True, put=0.8))
    return cs
