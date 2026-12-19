from __future__ import annotations

import bisect
import re
import sys

DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MONTH = re.compile(r"[0-9]{4}-[0-9]{2}")
ISO = re.compile(r"[0-9]{4}-W[0-9]{2}-[0-9]")
NUMBER = re.compile(r"-?[0-9]{1,7}")
KTH = {"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"}
WD_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WD_LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MDAYS = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
ARITY = {"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2, "isoweek": 1,
         "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1}


class Err(Exception):
    pass


def is_leap(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def dim(y: int, m: int) -> int:
    return 29 if m == 2 and is_leap(y) else MDAYS[m]


def year_start(y: int) -> int:
    """Day number of y-01-01, where 0001-01-01 is day 0."""
    p = y - 1
    return p * 365 + p // 4 - p // 100 + p // 400


def to_num(y: int, m: int, d: int) -> int:
    return year_start(y) + sum(dim(y, k) for k in range(1, m)) + d - 1


def from_num(n: int) -> tuple[int, int, int]:
    y = n * 400 // 146097 + 1
    while year_start(y + 1) <= n:
        y += 1
    while year_start(y) > n:
        y -= 1
    n -= year_start(y)
    m = 1
    while n >= dim(y, m):
        n -= dim(y, m)
        m += 1
    return y, m, n + 1


MAXN = to_num(9999, 12, 31)


def fmt(n: int) -> str:
    if not 0 <= n <= MAXN:
        raise Err("out of range")
    y, m, d = from_num(n)
    return f"{y:04d}-{m:02d}-{d:02d}"


def parse_date(tok: str) -> int | None:
    if not DATE.fullmatch(tok):
        return None
    y, m, d = int(tok[0:4]), int(tok[5:7]), int(tok[8:10])
    if not (1 <= y <= 9999 and 1 <= m <= 12 and 1 <= d <= dim(y, m)):
        return None
    return to_num(y, m, d)


def date_arg(tok: str) -> int:
    n = parse_date(tok)
    if n is None:
        raise Err("invalid date")
    return n


def number_arg(tok: str) -> int:
    if not NUMBER.fullmatch(tok):
        raise Err("bad number")
    return int(tok)


def iso_weeks(y: int) -> int:
    w = year_start(y) % 7  # weekday of January 1, 0 = Monday
    return 53 if w == 3 or (w == 2 and is_leap(y)) else 52


def isoweek(n: int) -> str:
    wd = n % 7
    thu = n - wd + 3
    ty = from_num(thu)[0]
    week = (thu - year_start(ty)) // 7 + 1
    return f"{ty:04d}-W{week:02d}-{wd + 1}"


def fromiso(tok: str) -> str:
    if not ISO.fullmatch(tok):
        raise Err("invalid date")
    y, w, d = int(tok[0:4]), int(tok[6:8]), int(tok[9])
    if not (1 <= y <= 9999 and 1 <= d <= 7 and 1 <= w <= iso_weeks(y)):
        raise Err("invalid date")
    jan4 = year_start(y) + 3
    monday1 = jan4 - jan4 % 7
    return fmt(monday1 + (w - 1) * 7 + d - 1)


def nth(ktok: str, wtok: str, mtok: str) -> str:
    if ktok not in KTH:
        raise Err("bad number")
    if wtok not in WD_SHORT:
        raise Err("bad weekday")
    if not MONTH.fullmatch(mtok):
        raise Err("invalid date")
    y, m = int(mtok[0:4]), int(mtok[5:7])
    if not (1 <= y <= 9999 and 1 <= m <= 12):
        raise Err("invalid date")
    k, t = int(ktok), WD_SHORT.index(wtok)
    first, last = to_num(y, m, 1), to_num(y, m, dim(y, m))
    if k > 0:
        n = first + (t - first % 7) % 7 + (k - 1) * 7
    else:
        n = last - (last % 7 - t) % 7 + (k + 1) * 7
    return fmt(n) if first <= n <= last else "NONE"


def weekdays_before(n: int) -> int:
    """Number of Monday-to-Friday days among day numbers 0 .. n-1."""
    return n // 7 * 5 + min(n % 7, 5)


def addmonths(n: int, k: int) -> str:
    y, m, d = from_num(n)
    idx = y * 12 + (m - 1) + k
    ny, nm = idx // 12, idx % 12 + 1
    if not 1 <= ny <= 9999:
        raise Err("out of range")
    return fmt(to_num(ny, nm, min(d, dim(ny, nm))))


def run(parts: list[str], holidays: list[int]) -> str:
    cmd, args = parts[0], parts[1:]
    if cmd not in ARITY or len(args) != ARITY[cmd]:
        raise Err("bad query")
    if cmd == "valid":
        return "NO" if parse_date(args[0]) is None else "YES"
    if cmd == "weekday":
        return WD_LONG[date_arg(args[0]) % 7]
    if cmd == "add":
        n = date_arg(args[0])
        return fmt(n + number_arg(args[1]))
    if cmd == "diff":
        a = date_arg(args[0])
        b = date_arg(args[1])
        return str(b - a)
    if cmd == "addmonths":
        n = date_arg(args[0])
        return addmonths(n, number_arg(args[1]))
    if cmd == "isoweek":
        return isoweek(date_arg(args[0]))
    if cmd == "fromiso":
        return fromiso(args[0])
    if cmd == "nth":
        return nth(*args)
    if cmd == "workdays":
        a = date_arg(args[0])
        b = date_arg(args[1])
        lo, hi = min(a, b), max(a, b)
        total = weekdays_before(hi + 1) - weekdays_before(lo)
        return str(total - (bisect.bisect_right(holidays, hi) - bisect.bisect_left(holidays, lo)))
    # holiday
    n = date_arg(args[0])
    i = bisect.bisect_left(holidays, n)
    if n % 7 < 5 and (i == len(holidays) or holidays[i] != n):
        holidays.insert(i, n)
    return "OK"


def solve(data: str) -> str:
    holidays: list[int] = []  # sorted, distinct, Monday-to-Friday only
    out = []
    for line in data.split("\n"):
        parts = [p for p in re.split(r"[ \t]+", line) if p]
        if not parts:
            continue
        try:
            out.append(run(parts, holidays))
        except Err as e:
            out.append(f"ERROR {e}")
    return "".join(s + "\n" for s in out)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
