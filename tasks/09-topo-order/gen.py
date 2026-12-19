import random


def dag(r: random.Random, n: int, m: int, cycle: bool = False) -> str:
    perm = list(range(1, n + 1))
    r.shuffle(perm)
    edges = []
    for _ in range(m):
        i, j = sorted(r.sample(range(n), 2)) if n > 1 else (0, 0)
        edges.append((perm[i], perm[j]))
    if edges and r.random() < 0.5:
        edges += r.sample(edges, min(len(edges), 5))  # duplicates
    if cycle and n > 1:
        i, j = sorted(r.sample(range(n), 2))
        k = r.randrange(i, j + 1)
        # path perm[i] -> perm[k] -> perm[j] -> perm[i]
        edges += [(perm[i], perm[k]), (perm[k], perm[j]), (perm[j], perm[i])]
    r.shuffle(edges)
    return f"{n} {len(edges)}\n" + "".join(f"{a} {b}\n" for a, b in edges)


def cases() -> list[str]:
    r = random.Random(909)
    cs = [
        "1 0\n",
        "1 1\n1 1\n",
        "3 0\n",
        "3 2\n3 1\n3 1\n",
        "4 3\n2 1\n3 2\n4 3\n",
        "4 4\n1 2\n2 3\n3 1\n4 4\n",
        "6 3\n6 1\n5 2\n4 3\n",
        "200000 0\n",
    ]
    cs.append(dag(r, 10, 12))
    cs.append(dag(r, 10, 12, cycle=True))
    cs.append(dag(r, 1000, 3000))
    cs.append(dag(r, 1000, 3000, cycle=True))
    cs.append(dag(r, 50000, 49990))
    cs.append(dag(r, 50000, 49990, cycle=True))
    chain = list(range(1, 200001))
    r.shuffle(chain)
    cs.append("200000 199999\n" + "".join(f"{chain[i]} {chain[i + 1]}\n" for i in range(199999)))
    return cs
