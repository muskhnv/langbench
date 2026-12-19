Dates are mapped to day ordinals with `datetime.date`, where 0001-01-01 is ordinal 1. Every result is range-checked on the ordinal or year before any `date` object is built, so nothing raises.

**Parsing**
- Each line is split on whitespace. A line with no tokens is skipped.
- The command and argument count are checked first.
- Then each argument is checked left to right. Format checks compare lengths, the `-` and `W` positions, and membership in an explicit `0123456789` set, so `+5` or a decimal point fails as specified.
- Numbers allow an optional `-` and 1 to 7 digits.
- A count `K` must be one of the ten exact strings `1`…`5`, `-1`…`-5`.

**`add` and `addmonths`**
- `add` adds N to the ordinal. The result must lie between 1 and the ordinal of 9999-12-31.
- `addmonths` computes `Y*12 + (M-1) + N`, splits it back into a target year and month, and rejects target years outside 1–9999. It then clamps the day to the target month's length.

**ISO weeks**
- `isoweek` uses `isocalendar()`.
- `fromiso` checks the week count with the stated rule: 53 weeks if January 1 is a Thursday, or a Wednesday in a leap year.
- It then finds the Monday of week 01 as January 4 minus its weekday offset. It adds `(w-1)*7 + (d-1)` and range-checks the result.

**`nth`**
- For positive K, the first matching day is `1 + (wd - wd_of_day1) % 7`. Adding 7·(K−1) gives the answer, or `NONE` if it passes the month end.
- For negative K, the method is the mirror image, counting back from the last day.

**`workdays`**
- `f(n) = (n//7)*5 + min(n%7, 5)` counts Monday–Friday ordinals in 1..n, because ordinal 1 is a Monday.
- The answer is `f(hi) - f(lo-1)`, minus the holidays in range. Holidays are kept as a sorted list of weekday ordinals only, without duplicates, and counted with `bisect`.

```python
import sys
from datetime import date
from bisect import bisect_left, bisect_right, insort

DIG = set("0123456789")
MDAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MAXORD = date(9999, 12, 31).toordinal()
WDN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WDS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
KS = {"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"}

def leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)

def mlen(y, m):
    if m == 2 and leap(y):
        return 29
    return MDAYS[m - 1]

def alld(s):
    return len(s) > 0 and all(c in DIG for c in s)

def pdate(s):
    if len(s) != 10 or s[4] != '-' or s[7] != '-':
        return None
    if not (alld(s[0:4]) and alld(s[5:7]) and alld(s[8:10])):
        return None
    y, m, d = int(s[0:4]), int(s[5:7]), int(s[8:10])
    if not (1 <= y <= 9999 and 1 <= m <= 12 and 1 <= d <= mlen(y, m)):
        return None
    return (y, m, d)

def pmonth(s):
    if len(s) != 7 or s[4] != '-':
        return None
    if not (alld(s[0:4]) and alld(s[5:7])):
        return None
    y, m = int(s[0:4]), int(s[5:7])
    if not (1 <= y <= 9999 and 1 <= m <= 12):
        return None
    return (y, m)

def nweeks(y):
    wd = date(y, 1, 1).weekday()
    if wd == 3 or (wd == 2 and leap(y)):
        return 53
    return 52

def piso(s):
    if len(s) != 10 or s[4] != '-' or s[5] != 'W' or s[8] != '-':
        return None
    if not (alld(s[0:4]) and alld(s[6:8]) and alld(s[9])):
        return None
    y, w, d = int(s[0:4]), int(s[6:8]), int(s[9])
    if not (1 <= y <= 9999 and 1 <= d <= 7):
        return None
    if not (1 <= w <= nweeks(y)):
        return None
    return (y, w, d)

def pnum(s):
    t = s[1:] if s.startswith('-') else s
    if not (1 <= len(t) <= 7) or not alld(t):
        return None
    return int(s)

def fmt(o):
    dd = date.fromordinal(o)
    return "%04d-%02d-%02d" % (dd.year, dd.month, dd.day)

def ordof(t):
    return date(t[0], t[1], t[2]).toordinal()

def f(n):
    if n <= 0:
        return 0
    return (n // 7) * 5 + min(n % 7, 5)

ARGC = {"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2, "isoweek": 1,
        "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1}

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    out = []
    hol = []
    holset = set()
    ID = "ERROR invalid date"
    BN = "ERROR bad number"
    OR = "ERROR out of range"
    for line in data.split('\n'):
        tk = line.split()
        if not tk:
            continue
        c = tk[0]
        a = tk[1:]
        if c not in ARGC or ARGC[c] != len(a):
            out.append("ERROR bad query")
            continue
        if c == "valid":
            out.append("YES" if pdate(a[0]) else "NO")
        elif c == "weekday":
            d = pdate(a[0])
            if not d:
                out.append(ID); continue
            out.append(WDN[date(*d).weekday()])
        elif c == "add":
            d = pdate(a[0])
            if not d:
                out.append(ID); continue
            n = pnum(a[1])
            if n is None:
                out.append(BN); continue
            o = ordof(d) + n
            if o < 1 or o > MAXORD:
                out.append(OR); continue
            out.append(fmt(o))
        elif c == "diff":
            d1 = pdate(a[0])
            if not d1:
                out.append(ID); continue
            d2 = pdate(a[1])
            if not d2:
                out.append(ID); continue
            out.append(str(ordof(d2) - ordof(d1)))
        elif c == "addmonths":
            d = pdate(a[0])
            if not d:
                out.append(ID); continue
            n = pnum(a[1])
            if n is None:
                out.append(BN); continue
            tot = d[0] * 12 + (d[1] - 1) + n
            ty, tm = tot // 12, tot % 12 + 1
            if ty < 1 or ty > 9999:
                out.append(OR); continue
            dd = min(d[2], mlen(ty, tm))
            out.append("%04d-%02d-%02d" % (ty, tm, dd))
        elif c == "isoweek":
            d = pdate(a[0])
            if not d:
                out.append(ID); continue
            ic = date(*d).isocalendar()
            out.append("%04d-W%02d-%d" % (ic[0], ic[1], ic[2]))
        elif c == "fromiso":
            w = piso(a[0])
            if not w:
                out.append(ID); continue
            y, wk, dw = w
            j4 = date(y, 1, 4)
            mon1 = j4.toordinal() - j4.weekday()
            o = mon1 + (wk - 1) * 7 + dw - 1
            if o < 1 or o > MAXORD:
                out.append(OR); continue
            out.append(fmt(o))
        elif c == "nth":
            if a[0] not in KS:
                out.append(BN); continue
            k = int(a[0])
            if a[1] not in WDS:
                out.append("ERROR bad weekday"); continue
            wd = WDS[a[1]]
            m = pmonth(a[2])
            if not m:
                out.append(ID); continue
            y, mm = m
            L = mlen(y, mm)
            if k > 0:
                w1 = date(y, mm, 1).weekday()
                day = 1 + (wd - w1) % 7 + 7 * (k - 1)
                if day > L:
                    out.append("NONE"); continue
            else:
                wl = date(y, mm, L).weekday()
                day = L - (wl - wd) % 7 - 7 * (-k - 1)
                if day < 1:
                    out.append("NONE"); continue
            out.append("%04d-%02d-%02d" % (y, mm, day))
        elif c == "workdays":
            d1 = pdate(a[0])
            if not d1:
                out.append(ID); continue
            d2 = pdate(a[1])
            if not d2:
                out.append(ID); continue
            o1, o2 = ordof(d1), ordof(d2)
            lo, hi = min(o1, o2), max(o1, o2)
            cnt = f(hi) - f(lo - 1)
            cnt -= bisect_right(hol, hi) - bisect_left(hol, lo)
            out.append(str(cnt))
        elif c == "holiday":
            d = pdate(a[0])
            if not d:
                out.append(ID); continue
            o = ordof(d)
            if (o - 1) % 7 < 5 and o not in holset:
                holset.add(o)
                insort(hol, o)
            out.append("OK")
    sys.stdout.write("".join(s + "\n" for s in out))

main()
```