The program tokenizes each line, validates the command and its arguments in the required error order, and answers each query using date ordinals where 0001-01-01 is day 1.

- **Conversions:** `datetime.date` handles ordinal and month/day conversions; it covers exactly 0001–9999 of the proleptic Gregorian calendar.
- **Range checks:** they are done on the integer ordinal (or on the target year for `addmonths`) before any date is built, so `datetime` never raises.
- **Tokenizing:** lines are split only on spaces and tabs, because Python's plain `split()` would also treat other control characters as separators.
- **Holidays:** only holidays falling on Monday–Friday are stored, in a sorted list. `workdays` uses a closed-form count of weekdays up to an ordinal, then subtracts the stored holidays in the range via binary search.
- **ISO weeks:** ISO weeks are computed from the Thursday of the date's week. `fromiso` starts from the Monday of the week containing January 4.

```python
import sys, re
from datetime import date
from bisect import bisect_left, bisect_right, insort

DATE_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
MONTH_RE = re.compile(r'[0-9]{4}-[0-9]{2}')
ISO_RE = re.compile(r'[0-9]{4}-W[0-9]{2}-[0-9]')
NUM_RE = re.compile(r'-?[0-9]{1,7}')
SPLIT_RE = re.compile(r'[ \t]+')
COUNTS = {'1', '2', '3', '4', '5', '-1', '-2', '-3', '-4', '-5'}
WDS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
WDNAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
MAXORD = date(9999, 12, 31).toordinal()

def leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)

def mlen(y, m):
    if m == 2:
        return 29 if leap(y) else 28
    return [31, 0, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]

def parse_date(s):
    if not DATE_RE.fullmatch(s):
        return None
    y = int(s[0:4]); m = int(s[5:7]); d = int(s[8:10])
    if y < 1 or y > 9999 or m < 1 or m > 12 or d < 1 or d > mlen(y, m):
        return None
    return date(y, m, d).toordinal()

def parse_month(s):
    if not MONTH_RE.fullmatch(s):
        return None
    y = int(s[0:4]); m = int(s[5:7])
    if y < 1 or y > 9999 or m < 1 or m > 12:
        return None
    return (y, m)

def wd(o):
    return (o - 1) % 7

def iso_weeks(y):
    j = date(y, 1, 1).toordinal()
    w = wd(j)
    if w == 3 or (leap(y) and w == 2):
        return 53
    return 52

def parse_iso(s):
    if not ISO_RE.fullmatch(s):
        return None
    y = int(s[0:4]); w = int(s[6:8]); d = int(s[9])
    if y < 1 or y > 9999 or d < 1 or d > 7 or w < 1 or w > iso_weeks(y):
        return None
    return (y, w, d)

def fmt(o):
    dt = date.fromordinal(o)
    return "%04d-%02d-%02d" % (dt.year, dt.month, dt.day)

def wcount(n):
    # weekdays among ordinals 1..n
    if n <= 0:
        return 0
    return (n // 7) * 5 + min(n % 7, 5)

ARGC = {'valid': 1, 'weekday': 1, 'add': 2, 'diff': 2, 'addmonths': 2, 'isoweek': 1,
        'fromiso': 1, 'nth': 3, 'workdays': 2, 'holiday': 1}

hol = []
holset = set()

def process(toks):
    cmd = toks[0]; args = toks[1:]
    if cmd not in ARGC or len(args) != ARGC[cmd]:
        return "ERROR bad query"
    if cmd == 'valid':
        return "YES" if parse_date(args[0]) is not None else "NO"
    if cmd == 'weekday':
        o = parse_date(args[0])
        if o is None: return "ERROR invalid date"
        return WDNAMES[wd(o)]
    if cmd == 'add':
        o = parse_date(args[0])
        if o is None: return "ERROR invalid date"
        if not NUM_RE.fullmatch(args[1]): return "ERROR bad number"
        r = o + int(args[1])
        if r < 1 or r > MAXORD: return "ERROR out of range"
        return fmt(r)
    if cmd == 'diff':
        a = parse_date(args[0])
        if a is None: return "ERROR invalid date"
        b = parse_date(args[1])
        if b is None: return "ERROR invalid date"
        return str(b - a)
    if cmd == 'addmonths':
        o = parse_date(args[0])
        if o is None: return "ERROR invalid date"
        if not NUM_RE.fullmatch(args[1]): return "ERROR bad number"
        n = int(args[1])
        dt = date.fromordinal(o)
        total = dt.year * 12 + (dt.month - 1) + n
        ty = total // 12; tm = total % 12 + 1
        if ty < 1 or ty > 9999: return "ERROR out of range"
        d = min(dt.day, mlen(ty, tm))
        return "%04d-%02d-%02d" % (ty, tm, d)
    if cmd == 'isoweek':
        o = parse_date(args[0])
        if o is None: return "ERROR invalid date"
        w = wd(o)
        t = o - w + 3
        td = date.fromordinal(t)
        doy = t - date(td.year, 1, 1).toordinal() + 1
        return "%04d-W%02d-%d" % (td.year, 1 + (doy - 1) // 7, w + 1)
    if cmd == 'fromiso':
        p = parse_iso(args[0])
        if p is None: return "ERROR invalid date"
        y, w, d = p
        j4 = date(y, 1, 4).toordinal()
        mon = j4 - wd(j4)
        r = mon + (w - 1) * 7 + d - 1
        if r < 1 or r > MAXORD: return "ERROR out of range"
        return fmt(r)
    if cmd == 'nth':
        if args[0] not in COUNTS: return "ERROR bad number"
        k = int(args[0])
        if args[1] not in WDS: return "ERROR bad weekday"
        tw = WDS.index(args[1])
        p = parse_month(args[2])
        if p is None: return "ERROR invalid date"
        y, m = p
        ml = mlen(y, m)
        first_o = date(y, m, 1).toordinal()
        if k > 0:
            fd = 1 + (tw - wd(first_o)) % 7
            day = fd + 7 * (k - 1)
            if day > ml: return "NONE"
        else:
            last_o = first_o + ml - 1
            ld = ml - (wd(last_o) - tw) % 7
            day = ld - 7 * (-k - 1)
            if day < 1: return "NONE"
        return "%04d-%02d-%02d" % (y, m, day)
    if cmd == 'workdays':
        a = parse_date(args[0])
        if a is None: return "ERROR invalid date"
        b = parse_date(args[1])
        if b is None: return "ERROR invalid date"
        if a > b: a, b = b, a
        cnt = wcount(b) - wcount(a - 1)
        cnt -= bisect_right(hol, b) - bisect_left(hol, a)
        return str(cnt)
    if cmd == 'holiday':
        o = parse_date(args[0])
        if o is None: return "ERROR invalid date"
        if wd(o) < 5 and o not in holset:
            holset.add(o)
            insort(hol, o)
        return "OK"
    return "ERROR bad query"

def main():
    data = sys.stdin.read().split('\n')
    out = []
    for line in data:
        s = line.strip(' \t')
        if not s:
            continue
        toks = SPLIT_RE.split(s)
        out.append(process(toks))
    sys.stdout.write(''.join(x + '\n' for x in out))

main()
```