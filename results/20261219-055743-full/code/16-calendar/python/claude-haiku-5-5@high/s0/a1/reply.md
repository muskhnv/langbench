```python
import sys
import bisect
from datetime import date

DIG = set('0123456789')
MAXO = date(9999, 12, 31).toordinal()
DAYNAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SHORTNAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
COUNTS = {'1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '-1': -1, '-2': -2, '-3': -3, '-4': -4, '-5': -5}
ARITY = {'valid': 1, 'weekday': 1, 'add': 2, 'diff': 2, 'addmonths': 2, 'isoweek': 1,
         'fromiso': 1, 'nth': 3, 'workdays': 2, 'holiday': 1}


def isdig(s):
    return all(c in DIG for c in s)


def leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def mlen(y, m):
    if m == 2:
        return 29 if leap(y) else 28
    return [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]


def weeks_in_year(y):
    j1 = date(y, 1, 1).weekday()
    if j1 == 3 or (leap(y) and j1 == 2):
        return 53
    return 52


def parse_date(t):
    if len(t) != 10 or t[4] != '-' or t[7] != '-':
        return None
    a, b, c = t[0:4], t[5:7], t[8:10]
    if not (isdig(a) and isdig(b) and isdig(c)):
        return None
    y, m, d = int(a), int(b), int(c)
    if y < 1 or m < 1 or m > 12:
        return None
    if d < 1 or d > mlen(y, m):
        return None
    return (y, m, d)


def parse_month(t):
    if len(t) != 7 or t[4] != '-':
        return None
    a, b = t[0:4], t[5:7]
    if not (isdig(a) and isdig(b)):
        return None
    y, m = int(a), int(b)
    if y < 1 or m < 1 or m > 12:
        return None
    return (y, m)


def parse_iso(t):
    if len(t) != 10 or t[4] != '-' or t[5] != 'W' or t[8] != '-':
        return None
    a, b, c = t[0:4], t[6:8], t[9]
    if not (isdig(a) and isdig(b) and isdig(c)):
        return None
    y, w, d = int(a), int(b), int(c)
    if y < 1:
        return None
    if d < 1 or d > 7:
        return None
    if w < 1 or w > weeks_in_year(y):
        return None
    return (y, w, d)


def parse_num(t):
    neg = t.startswith('-')
    body = t[1:] if neg else t
    if not (1 <= len(body) <= 7 and isdig(body)):
        return None
    v = int(body)
    return -v if neg else v


def parse_count(t):
    return COUNTS.get(t)


def fmt_ord(o):
    dt = date.fromordinal(o)
    return "%04d-%02d-%02d" % (dt.year, dt.month, dt.day)


def fmt_ymd(y, m, d):
    return "%04d-%02d-%02d" % (y, m, d)


def W(n):
    # number of weekday (Mon-Fri) ordinals in [1..n]; ordinal 1 is Monday
    return 5 * (n // 7) + min(n % 7, 5)


def is_weekday_ord(o):
    return (o - 1) % 7 < 5


holidays = []  # sorted ordinals of weekday holidays


def process(tokens):
    global holidays
    cmd = tokens[0]
    args = tokens[1:]
    if cmd not in ARITY or len(args) != ARITY[cmd]:
        return "ERROR bad query"

    if cmd == 'valid':
        return "YES" if parse_date(args[0]) is not None else "NO"

    if cmd == 'weekday':
        p = parse_date(args[0])
        if p is None:
            return "ERROR invalid date"
        o = date(*p).toordinal()
        return DAYNAMES[date.fromordinal(o).weekday()]

    if cmd == 'add':
        p = parse_date(args[0])
        if p is None:
            return "ERROR invalid date"
        n = parse_num(args[1])
        if n is None:
            return "ERROR bad number"
        o = date(*p).toordinal() + n
        if o < 1 or o > MAXO:
            return "ERROR out of range"
        return fmt_ord(o)

    if cmd == 'diff':
        p1 = parse_date(args[0])
        if p1 is None:
            return "ERROR invalid date"
        p2 = parse_date(args[1])
        if p2 is None:
            return "ERROR invalid date"
        return str(date(*p2).toordinal() - date(*p1).toordinal())

    if cmd == 'addmonths':
        p = parse_date(args[0])
        if p is None:
            return "ERROR invalid date"
        n = parse_num(args[1])
        if n is None:
            return "ERROR bad number"
        y, m, d = p
        total = y * 12 + (m - 1) + n
        ny = total // 12
        nm = total % 12 + 1
        if ny < 1 or ny > 9999:
            return "ERROR out of range"
        nd = min(d, mlen(ny, nm))
        return fmt_ymd(ny, nm, nd)

    if cmd == 'isoweek':
        p = parse_date(args[0])
        if p is None:
            return "ERROR invalid date"
        o = date(*p).toordinal()
        iy, iw, iwd = date.fromordinal(o).isocalendar()
        return "%04d-W%02d-%d" % (iy, iw, iwd)

    if cmd == 'fromiso':
        p = parse_iso(args[0])
        if p is None:
            return "ERROR invalid date"
        y, w, d = p
        jan4 = date(y, 1, 4).toordinal()
        monday = jan4 - date(y, 1, 4).weekday()
        o = monday + 7 * (w - 1) + (d - 1)
        if o < 1 or o > MAXO:
            return "ERROR out of range"
        return fmt_ord(o)

    if cmd == 'nth':
        k = parse_count(args[0])
        if k is None:
            return "ERROR bad number"
        if args[1] not in SHORTNAMES:
            return "ERROR bad weekday"
        wd = SHORTNAMES.index(args[1])
        pm = parse_month(args[2])
        if pm is None:
            return "ERROR invalid date"
        y, m = pm
        L = mlen(y, m)
        if k > 0:
            fw = date(y, m, 1).weekday()
            first_occ = 1 + (wd - fw) % 7
            day = first_occ + 7 * (k - 1)
            if day > L:
                return "NONE"
        else:
            lw = date(y, m, L).weekday()
            last_occ = L - (lw - wd) % 7
            day = last_occ - 7 * (-k - 1)
            if day < 1:
                return "NONE"
        return fmt_ymd(y, m, day)

    if cmd == 'workdays':
        p1 = parse_date(args[0])
        if p1 is None:
            return "ERROR invalid date"
        p2 = parse_date(args[1])
        if p2 is None:
            return "ERROR invalid date"
        o1 = date(*p1).toordinal()
        o2 = date(*p2).toordinal()
        lo, hi = min(o1, o2), max(o1, o2)
        cnt = W(hi) - W(lo - 1)
        cnt -= (bisect.bisect_right(holidays, hi) - bisect.bisect_left(holidays, lo))
        return str(cnt)

    if cmd == 'holiday':
        p = parse_date(args[0])
        if p is None:
            return "ERROR invalid date"
        o = date(*p).toordinal()
        if is_weekday_ord(o):
            i = bisect.bisect_left(holidays, o)
            if i == len(holidays) or holidays[i] != o:
                holidays.insert(i, o)
        return "OK"

    return "ERROR bad query"


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    out = []
    for line in data.split('\n'):
        tokens = [t for t in line.replace('\t', ' ').split(' ') if t != '']
        if not tokens:
            continue
        out.append(process(tokens))
    if out:
        sys.stdout.write('\n'.join(out) + '\n')
    sys.exit(0)


main()
```