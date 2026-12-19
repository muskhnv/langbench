Dates are converted to day numbers with `datetime.date.toordinal()`, which uses the same proleptic Gregorian calendar over 0001–9999. Results are computed on these numbers and range-checked before being turned back into dates.

- **Validation:** each argument type has a strict ASCII regex (`[0-9]`, not `\d`), checked with `fullmatch`. Range checks (year, month, day, ISO week count) come after the format check.
- **Error order:** a wrong command or argument count is reported first. Then arguments are checked left to right. Out-of-range results are checked last.
- **`fromiso`:**
  1. Week 1 starts on the Monday of the week that contains January 4.
  2. The result is that Monday + (week − 1)·7 + (weekday − 1).
  3. If this falls outside ordinals 1 … `date(9999,12,31).toordinal()`, the answer is `ERROR out of range`. For example, `9999-W52-6` would be 10000-01-01.
- **`addmonths`:**
  1. Compute `total = Y·12 + (M−1) + N`; the target year is `total // 12` and the month is `total % 12 + 1`.
  2. Clamp the day to the length of the target month.
  3. If the target year is outside 0001–9999, report out of range.
- **`nth`:**
  - For positive K, find the first matching weekday from the month's first day, then step forward 7 days at a time.
  - For negative K, find the last matching weekday from the month's last day, then step backward.
  - If the result falls outside the month, print `NONE`.
- **`workdays`:**
  - Ordinal 1 is a Monday, so the number of weekdays among ordinals 1..n is `(n // 7)·5 + min(n % 7, 5)`.
  - The count for a range is the difference of two such values.
  - Holidays that fall on weekdays are kept in a sorted list without duplicates. The ones inside the range are found with `bisect` and subtracted.

```python
import sys, re, bisect
from datetime import date

DATE_RE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}')
MONTH_RE = re.compile(r'[0-9]{4}-[0-9]{2}')
ISO_RE = re.compile(r'[0-9]{4}-W[0-9]{2}-[0-9]')
NUM_RE = re.compile(r'-?[0-9]{1,7}')
KSET = {'1','2','3','4','5','-1','-2','-3','-4','-5'}
WDS = {'Mon':0,'Tue':1,'Wed':2,'Thu':3,'Fri':4,'Sat':5,'Sun':6}
NAMES = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
MAXORD = date(9999,12,31).toordinal()

def leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)

def mlen(y, m):
    if m == 2:
        return 29 if leap(y) else 28
    return [31,0,31,30,31,30,31,31,30,31,30,31][m-1]

def pdate(s):
    if not DATE_RE.fullmatch(s):
        return None
    y = int(s[0:4]); m = int(s[5:7]); d = int(s[8:10])
    if not (1 <= y <= 9999 and 1 <= m <= 12 and 1 <= d <= mlen(y, m)):
        return None
    return date(y, m, d)

def pmonth(s):
    if not MONTH_RE.fullmatch(s):
        return None
    y = int(s[0:4]); m = int(s[5:7])
    if not (1 <= y <= 9999 and 1 <= m <= 12):
        return None
    return (y, m)

def isoweeks(y):
    wd = date(y, 1, 1).weekday()
    if wd == 3 or (leap(y) and wd == 2):
        return 53
    return 52

def piso(s):
    if not ISO_RE.fullmatch(s):
        return None
    y = int(s[0:4]); w = int(s[6:8]); d = int(s[9])
    if not (1 <= y <= 9999 and 1 <= d <= 7):
        return None
    if not (1 <= w <= isoweeks(y)):
        return None
    return (y, w, d)

def pnum(s):
    if not NUM_RE.fullmatch(s):
        return None
    return int(s)

def fmt(d):
    return "%04d-%02d-%02d" % (d.year, d.month, d.day)

def wcount(n):
    if n <= 0:
        return 0
    return (n // 7) * 5 + min(n % 7, 5)

ARGC = {'valid':1,'weekday':1,'add':2,'diff':2,'addmonths':2,'isoweek':1,
        'fromiso':1,'nth':3,'workdays':2,'holiday':1}

holidays = []  # sorted ordinals of weekday holidays
hset = set()

def process(t):
    cmd = t[0]; args = t[1:]
    if cmd not in ARGC or len(args) != ARGC[cmd]:
        return "ERROR bad query"
    BD = "ERROR invalid date"
    if cmd == 'valid':
        return "YES" if pdate(args[0]) is not None else "NO"
    if cmd == 'weekday':
        d = pdate(args[0])
        if d is None: return BD
        return NAMES[d.weekday()]
    if cmd == 'add':
        d = pdate(args[0])
        if d is None: return BD
        n = pnum(args[1])
        if n is None: return "ERROR bad number"
        o = d.toordinal() + n
        if not (1 <= o <= MAXORD): return "ERROR out of range"
        return fmt(date.fromordinal(o))
    if cmd == 'diff':
        a = pdate(args[0])
        if a is None: return BD
        b = pdate(args[1])
        if b is None: return BD
        return str(b.toordinal() - a.toordinal())
    if cmd == 'addmonths':
        d = pdate(args[0])
        if d is None: return BD
        n = pnum(args[1])
        if n is None: return "ERROR bad number"
        total = d.year * 12 + (d.month - 1) + n
        ty = total // 12; tm = total % 12 + 1
        if not (1 <= ty <= 9999): return "ERROR out of range"
        dd = min(d.day, mlen(ty, tm))
        return fmt(date(ty, tm, dd))
    if cmd == 'isoweek':
        d = pdate(args[0])
        if d is None: return BD
        y, w, wd = d.isocalendar()
        return "%04d-W%02d-%d" % (y, w, wd)
    if cmd == 'fromiso':
        r = piso(args[0])
        if r is None: return BD
        y, w, dd = r
        j4 = date(y, 1, 4)
        mon = j4.toordinal() - j4.weekday()
        o = mon + (w - 1) * 7 + (dd - 1)
        if not (1 <= o <= MAXORD): return "ERROR out of range"
        return fmt(date.fromordinal(o))
    if cmd == 'nth':
        if args[0] not in KSET: return "ERROR bad number"
        k = int(args[0])
        if args[1] not in WDS: return "ERROR bad weekday"
        wd = WDS[args[1]]
        mm = pmonth(args[2])
        if mm is None: return BD
        y, m = mm
        L = mlen(y, m)
        if k > 0:
            fw = date(y, m, 1).weekday()
            first = 1 + (wd - fw) % 7
            day = first + (k - 1) * 7
            if day > L: return "NONE"
        else:
            lw = date(y, m, L).weekday()
            last = L - (lw - wd) % 7
            day = last - (-k - 1) * 7
            if day < 1: return "NONE"
        return fmt(date(y, m, day))
    if cmd == 'workdays':
        a = pdate(args[0])
        if a is None: return BD
        b = pdate(args[1])
        if b is None: return BD
        lo = min(a.toordinal(), b.toordinal())
        hi = max(a.toordinal(), b.toordinal())
        c = wcount(hi) - wcount(lo - 1)
        c -= bisect.bisect_right(holidays, hi) - bisect.bisect_left(holidays, lo)
        return str(c)
    if cmd == 'holiday':
        d = pdate(args[0])
        if d is None: return BD
        o = d.toordinal()
        if d.weekday() < 5 and o not in hset:
            hset.add(o)
            bisect.insort(holidays, o)
        return "OK"
    return "ERROR bad query"

def main():
    data = sys.stdin.read().split('\n')
    out = []
    for line in data:
        t = line.split()
        if not t:
            continue
        out.append(process(t))
    sys.stdout.write(''.join(x + '\n' for x in out))

main()
```