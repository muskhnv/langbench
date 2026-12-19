import random


def sp(r):
    return r.choice(["", "", " ", " ", "  ", "\t"])


def expr(r: random.Random, depth: int, budget: list) -> str:
    if depth == 0 or budget[0] <= 1 or r.random() < 0.25:
        budget[0] -= 1
        return str(r.choice([0, 0, 1, 2, 3, 5, 7, 10, 12, 17, 20, 30]))
    x = r.random()
    if x < 0.15:
        return "-" + sp(r) + expr(r, depth - 1, budget)
    if x < 0.3:
        return "(" + sp(r) + expr(r, depth - 1, budget) + sp(r) + ")"
    op = r.choice("+-*/%+-*")
    return expr(r, depth - 1, budget) + sp(r) + op + sp(r) + expr(r, depth - 1, budget)


def mutate(r: random.Random, s: str) -> str:
    i = r.randrange(len(s) + 1)
    k = r.random()
    if k < 0.35:
        return s[:i] + r.choice(["(", ")", "+", "*", "/", " 1", "1 ", "--", "-"]) + s[i:]
    if k < 0.7 and s:
        return s[:i] + s[i + 1:]
    return s[:i] + r.choice([".", "^", "x", "+-", "()"]) + s[i:]


def cases() -> list[str]:
    r = random.Random(303)
    cs = [
        "\n   \n\t\n",
        "1 2\n()\n(1)(2)\n2 (3)\n+5\n1 +\n* 2\n3.5\n2 ^ 3\n007 + 0010\n",
        "1000000000000000000 - 1\n999999999999999999 + 1\n-1000000000000000000 / 7\n1000000000000000000 % 7\n-1000000000000000000 % -7\n",
        "7 / -2\n-7 / -2\n7 % -3\n-7 % -3\n0 / 5\n0 % -5\n5 % 0\n0 / 0\n",
        "1 / 0 +\n(1 / 0\n1 / (0)\n1 % (2 - 2) * 0\n- - - -1\n-(-(-(1)))\n",
        "8 - 3 - 2\n100 / 10 / 5\n2 * 3 % 4\n100 % 7 % 3\n1 - -1\n1--1\n1 - - - 1\n",
        "(" * 1000 + "42" + ")" * 1000 + "\n" + "(" * 1000 + "42" + ")" * 999 + "\n" + "-" * 999 + "1\n",
    ]
    for count, depth in [(40, 3), (200, 5), (1000, 7)]:
        lines = []
        for _ in range(count):
            s = expr(r, depth, [7])
            if r.random() < 0.2:
                s = mutate(r, s)
            lines.append(sp(r) + s + sp(r))
        cs.append("".join(ln + "\n" for ln in lines))
    return cs
