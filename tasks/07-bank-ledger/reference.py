from __future__ import annotations

import re
import sys

AMOUNT = re.compile(r"[0-9]{1,15}(\.[0-9]{1,2})?")
ARITY = {"OPEN": 2, "DEPOSIT": 3, "WITHDRAW": 3, "TRANSFER": 4}


def cents(tok: str) -> int | None:
    if not AMOUNT.fullmatch(tok):
        return None
    whole, _, frac = tok.partition(".")
    c = int(whole) * 100 + int((frac + "00")[:2])
    return c if c > 0 else None


def run(parts: list[str], acc: dict[str, int]) -> str:
    cmd = parts[0]
    if cmd not in ARITY or len(parts) != ARITY[cmd]:
        return "ERR bad command"
    if cmd == "OPEN":
        if parts[1] in acc:
            return "ERR account exists"
        acc[parts[1]] = 0
        return "OK"
    amt = cents(parts[-1])
    if amt is None:
        return "ERR invalid amount"
    names = parts[1:-1]
    if any(n not in acc for n in names):
        return "ERR no such account"
    if cmd == "DEPOSIT":
        acc[names[0]] += amt
        return "OK"
    if cmd == "TRANSFER" and names[0] == names[1]:
        return "ERR same account"
    if acc[names[0]] < amt:
        return "ERR insufficient funds"
    acc[names[0]] -= amt
    if cmd == "TRANSFER":
        acc[names[1]] += amt
    return "OK"


def solve(data: str) -> str:
    acc: dict[str, int] = {}
    out = []
    for line in data.split("\n"):
        parts = line.split()
        if parts:
            out.append(run(parts, acc))
    out.append("BALANCES")
    for name in sorted(acc, key=lambda s: s.encode()):
        c = acc[name]
        out.append(f"{name} {c // 100}.{c % 100:02d}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
