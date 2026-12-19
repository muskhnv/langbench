```python
import sys
from datetime import date

DIG = set('0123456789')
MAXO = date(9999, 12, 31).toordinal()
NAMES_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
NAMES_LONG = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
COUNTS = {'1': 1, '2': 2, '3': 3, '4': 4, '5': 5,
          '-1': -1, '-2': -2, '-3': -3, '-4': -4, '-5': -5}
ARITY = {'valid': 1, 'weekday': 1, 'add': 2, 'diff': 2, 'addmonths': 2,
         'isoweek': 1, 'fromiso': 1, 'nth': 3, 'workdays': 2, 'holiday': 1}


def isdig(s):
    return len(s) > 0 and all(c in DIG for c in s)


def leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def mdays(y, m):
    if m == 2:
        return 29 if leap(y) else 28
    return 31 if m in (1, 3, 5, 7, 8, 10, 12) else 30


def parse_date(s):
    if len(s) != 10 or s[4] != '-' or s[7] != '-':
        return None
    a, b, c = s[0:4], s[5:7], s[8:10]
    if not (isdig(a) and isdig(b) and isdig(c)):
        return None
    y, m, d = int(a), int(b), int(c)
    if y < 1 or m < 1 or m > 12:
        return None
    if d < 1 or d > mdays(y, m):
        return None
    return date(y, m, d).toordinal()


def parse_month(s):
    if len(s) != 7 or s[4] != '-':
        return None
    a, b = s[0:4], s[5:7]
    if not (isdig(a) and isdig(b)):
        return None
    y, m = int(a), int(b)
    if y < 1 or m < 1 or m > 12:
        return None
    return (y, m)


def numweeks(y):
    j = date(y, 1, 1).isoweekday()
    if j == 4 or (leap(y) and j == 3):
        return 53
    return 52


def parse_isoweek(s):
    if len(s) != 10 or s[4] != '-' or s[5] != 'W' or s[8] != '-':
        return None
    a, b, c = s[0:4], s[6:8], s[9]
    if not (isdig(a) and isdig(b) and isdig(c)):
        return None
    y, ww, d = int(a), int(b), int(c)
    if y < 1 or d < 1 or d > 7:
        return None
    if ww < 1 or ww > numweeks(y):
        return None
    return (y, ww, d)


def iso_to_ord(y, ww, d):
    j4 = date(y, 1, 4)
    mon1 = j4.toordinal() - (j4.isoweekday() - 1)
    return mon1 + 7 * (ww - 1) + (d - 1)


def ord_to_iso(o):
    dt = date.fromordinal(o)
    wd = dt.isoweekday()
    T = o + (4 - wd)
    ty = date.fromordinal(T).year
    t = T - date(ty, 1, 1).toordinal() + 1
    week = 1 + (t - 1) // 7
    return "%04d-W%02d-%d" % (ty, week, wd)


def parse_num(s):
    t = s[1:] if s.startswith('-') else s
    if not (1 <= len(t) <= 7 and isdig(t)):
        return None
    return int(s)


def fmt_ord(o):
    dt = date.fromordinal(o)
    return "%04d-%02d-%02d" % (dt.year, dt.month, dt.day)


def fmt_ymd(y, m, d):
    return "%04d-%02d-%02d" % (y, m, d)


def g(n):
    return (n // 7) * 5 + min(n % 7, 5)


def main():
    data = sys.stdin.read()
    out = []
    holidays = set()
    for raw in data.split('\n'):
        toks = raw.split()
        if not toks:
            continue
        cmd = toks[0]
        args = toks[1:]
        if cmd not in ARITY or len(args) != ARITY[cmd]:
            out.append('ERROR bad query')
            continue

        if cmd == 'valid':
            o = parse_date(args[0])
            out.append('YES' if o is not None else 'NO')

        elif cmd == 'weekday':
            o = parse_date(args[0])
            if o is None:
                out.append('ERROR invalid date')
            else:
                out.append(NAMES_LONG[date.fromordinal(o).weekday()])

        elif cmd == 'add':
            o = parse_date(args[0])
            if o is None:
                out.append('ERROR invalid date')
                continue
            n = parse_num(args[1])
            if n is None:
                out.append('ERROR bad number')
                continue
            r = o + n
            if r < 1 or r > MAXO:
                out.append('ERROR out of range')
            else:
                out.append(fmt_ord(r))

        elif cmd == 'diff':
            o1 = parse_date(args[0])
            if o1 is None:
                out.append('ERROR invalid date')
                continue
            o2 = parse_date(args[1])
            if o2 is None:
                out.append('ERROR invalid date')
                continue
            out.append(str(o2 - o1))

        elif cmd == 'addmonths':
            o = parse_date(args[0])
            if o is None:
                out.append('ERROR invalid date')
                continue
            n = parse_num(args[1])
            if n is None:
                out.append('ERROR bad number')
                continue
            dt = date.fromordinal(o)
            total = dt.year * 12 + (dt.month - 1) + n
            ny, nm0 = divmod(total, 12)
            nm = nm0 + 1
            if ny < 1 or ny > 9999:
                out.append('ERROR out of range')
                continue
            nd = min(dt.day, mdays(ny, nm))
            out.append(fmt_ymd(ny, nm, nd))

        elif cmd == 'isoweek':
            o = parse_date(args[0])
            if o is None:
                out.append('ERROR invalid date')
            else:
                out.append(ord_to_iso(o))

        elif cmd == 'fromiso':
            p = parse_isoweek(args[0])
            if p is None:
                out.append('ERROR invalid date')
                continue
            r = iso_to_ord(*p)
            if r < 1 or r > MAXO:
                out.append('ERROR out of range')
            else:
                out.append(fmt_ord(r))

        elif cmd == 'nth':
            k = COUNTS.get(args[0])
            if k is None:
                out.append('ERROR bad number')
                continue
            if args[1] not in NAMES_SHORT:
                out.append('ERROR bad weekday')
                continue
            target = NAMES_SHORT.index(args[1])
            ym = parse_month(args[2])
            if ym is None:
                out.append('ERROR invalid date')
                continue
            y, m = ym
            L = mdays(y, m)
            if k > 0:
                fwd = date(y, m, 1).weekday()
                off = (target - fwd) % 7
                day = 1 + off + 7 * (k - 1)
                if day > L:
                    out.append('NONE')
                else:
                    out.append(fmt_ymd(y, m, day))
            else:
                lwd = date(y, m, L).weekday()
                off = (lwd - target) % 7
                day = L - off - 7 * (-k - 1)
                if day < 1:
                    out.append('NONE')
                else:
                    out.append(fmt_ymd(y, m, day))

        elif cmd == 'workdays':
            o1 = parse_date(args[0])
            if o1 is None:
                out.append('ERROR invalid date')
                continue
            o2 = parse_date(args[1])
            if o2 is None:
                out.append('ERROR invalid date')
                continue
            a, b = min(o1, o2), max(o1, o2)
            cnt = g(b) - g(a - 1)
            for h in holidays:
                if a <= h <= b and (h - 1) % 7 < 5:
                    cnt -= 1
            out.append(str(cnt))

        elif cmd == 'holiday':
            o = parse_date(args[0])
            if o is None:
                out.append('ERROR invalid date')
            else:
                holidays.add(o)
                out.append('OK')

    if out:
        sys.stdout.write('\n'.join(out) + '\n')


main()
sys.exit(0)
```