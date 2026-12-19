import random

BAD_AMOUNTS = ["0", "0.00", "0.0", "1.", ".5", "1.234", "-3", "+3", "1e3", "abc", "1,50", "1000000000000000", "12.5.1", "0x10", ""]


def amount(r: random.Random) -> str:
    x = r.random()
    if x < 0.08:
        return r.choice(BAD_AMOUNTS) or "1..2"
    whole = str(r.randint(0, 5000))
    if r.random() < 0.1:
        whole = "00" + whole
    if x < 0.5:
        return whole if whole.strip("0") else "1"
    return whole + "." + str(r.randint(0, 99)).zfill(r.choice([1, 2])) if r.random() < 0.5 else whole + "." + str(r.randint(0, 9))


def script(r: random.Random, n: int, names: list[str]) -> str:
    lines = []
    for _ in range(n):
        x = r.random()
        a, b = r.choice(names), r.choice(names)
        if x < 0.12:
            lines.append(f"OPEN {a}")
        elif x < 0.42:
            lines.append(f"DEPOSIT {a} {amount(r)}")
        elif x < 0.62:
            lines.append(f"WITHDRAW {a} {amount(r)}")
        elif x < 0.9:
            lines.append(f"TRANSFER {a} {b if r.random() < 0.9 else a} {amount(r)}")
        elif x < 0.93:
            lines.append(r.choice(["", "   ", "\t"]))
        else:
            lines.append(r.choice([
                f"open {a}", f"OPEN", f"OPEN {a} {b}", f"DEPOSIT {a}", f"TRANSFER {a} {b}",
                f"WITHDRAW {a} 5 extra", "BALANCE", f"Deposit {a} 1", f"  DEPOSIT   {a}   {amount(r)}  ",
            ]))
    return "".join(ln + "\n" for ln in lines)


def cases() -> list[str]:
    r = random.Random(707)
    cs = [
        "",
        "\n  \n",
        "OPEN a\nDEPOSIT a 0.01\nWITHDRAW a 0.01\nWITHDRAW a 0.01\n",
        "OPEN a\nTRANSFER a a 5\nTRANSFER a b 5\nTRANSFER b a 5\nTRANSFER b a 0\nTRANSFER a a 0\n",
        "OPEN x\nDEPOSIT x 999999999999980.99\nDEPOSIT x 007.5\nDEPOSIT x 1.5\nDEPOSIT x 1.05\n",
        "OPEN B\nOPEN a\nOPEN _\nOPEN Z9\nOPEN b\nDEPOSIT b 3\n",
        "WITHDRAW ghost -1\nWITHDRAW ghost 1\nTRANSFER ghost ghost 1\nOPEN ghost\nTRANSFER ghost ghost 1\n",
    ]
    for n, k in [(60, 4), (800, 10), (20000, 50), (200000, 300)]:
        names = sorted({"".join(r.choice("abcdefgABC_19") for _ in range(r.randint(1, 6))) for _ in range(k)})
        cs.append(script(r, n, names))
    return cs
