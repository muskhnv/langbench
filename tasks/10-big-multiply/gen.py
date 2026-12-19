import random


def num(r: random.Random, digits: int, neg: bool | None = None) -> str:
    s = str(r.randint(1, 9)) + "".join(r.choice("0123456789") for _ in range(digits - 1))
    if neg is None:
        neg = r.random() < 0.5
    return ("-" if neg else "") + s


def cases() -> list[str]:
    r = random.Random(1010)
    cs = [
        "0\n0\n",
        "0\n-5\n",
        "-7\n0\n",
        "-1\n-1\n",
        "9\n9\n",
        "4294967296\n4294967296\n",
        "9223372036854775807\n9223372036854775807\n",
        "-9223372036854775808\n2\n",
        "1" + "0" * 99 + "\n" + "-1" + "0" * 99 + "\n",
        "9" * 500 + "\n" + "9" * 500 + "\n",
    ]
    for da, db in [(3, 25), (40, 40), (300, 7), (1000, 1000), (5000, 3000), (20000, 20000), (1, 20000)]:
        cs.append(num(r, da) + "\n" + num(r, db) + "\n")
    return cs
