```python
import sys


class Err(Exception):
    pass


DIGITS = set('0123456789')
MONTHLEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
DAYNAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
WDS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
COUNTS = {'1': 1, '2': 2, '3': 3, '4': 4, '5': 5,
          '-1': -1, '-2': -2, '-3': -3, '-4': -4, '-5': -5}


def is_leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def mlen(y, m):
    if m == 2 and is_leap(y):
        return 29
    return MONTHLEN[m - 1]


def dby(y):
    z = y - 1
    return z * 365 + z // 4 - z // 100 + z // 400


def ymd_to_ord(y, m, d):
    o = dby(y)
    for i in range(1, m):
        o += mlen(y, i)
    return o + d - 1


def ord_to_ymd(n):
    y = (n * 400) // 146097 + 1
    while dby(y + 1) <= n:
        y += 1
    while dby(y) > n:
        y -= 1
    doy = n - dby(y)
    m = 1
    while doy >= mlen(y, m):
        doy -= mlen(y, m)
        m += 1
    return y, m, doy + 1


MAXORD = dby(10000) - 1


def all_digits(s):
    return len(s) > 0 and all(c in DIGITS for c in s)


def parse_date(s):
    if len(s) != 10 or s[4] != '-' or s[7] != '-':
        return None
    if not all_digits(s[0:4] + s[5:7] + s[8:10]):
        return None
    y = int(s[0:4])
    m = int(s[5:7])
    d = int(s[8:10])
    if not (1 <= y <= 9999 and 1 <= m <= 12 and 1 <= d <= mlen(y, m)):
        return None
    return (y, m, d)


def parse_month(s):
    if len(s) != 7 or s[4] != '-':
        return None
    if not all_digits(s[0:4] + s[5:7]):
        return None
    y = int(s[0:4])
    m = int(s[5:7])
    if not (1 <= y <= 9999 and 1 <= m <= 12):
        return None
    return (y, m)


def numweeks(y):
    j1 = dby(y) % 7
    if j1 == 3 or (is_leap(y) and j1 == 2):
        return 53
    return 52


def parse_week(s):
    if len(s) != 10 or s[4] != '-' or s[5] != 'W' or s[8] != '-':
        return None
    if not all_digits(s[0:4] + s[6:8] + s[9]):
        return None
    y = int(s[0:4])
    w = int(s[6:8])
    dd = int(s[9])
    if not (1 <= y <= 9999):
        return None
    if not (1 <= w <= numweeks(y)):
        return None
    if not (1 <= dd <= 7):
        return None
    return (y, w, dd)


def parse_num(s):
    neg = s.startswith('-')
    body = s[1:] if neg else s
    if not (1 <= len(body) <= 7) or not all_digits(body):
        return None
    v = int(body)
    return -v if neg else v


def get_date(s):
    r = parse_date(s)
    if r is None:
        raise Err('invalid date')
    return r


def get_ord(s):
    y, m, d = get_date(s)
    return ymd_to_ord(y, m, d)


def get_month(s):
    r = parse_month(s)
    if r is None:
        raise Err('invalid date')
    return r


def get_week(s):
    r = parse_week(s)
    if r is None:
        raise Err('invalid date')
    return r


def get_num(s):
    v = parse_num(s)
    if v is None:
        raise Err('bad number')
    return v


def get_count(s):
    if s in COUNTS:
        return COUNTS[s]
    raise Err('bad number')


def get_wd(s):
    if s in WDS:
        return WDS.index(s)
    raise Err('bad weekday')


def fmt(y, m, d):
    return "%04d-%02d-%02d" % (y, m, d)


def weekdays_upto(n):
    # number of k in [0, n] with k % 7 < 5
    if n < 0:
        return 0
    cnt = n + 1
    return (cnt // 7) * 5 + min(cnt % 7, 5)


CMDS = {'valid': 1, 'weekday': 1, 'add': 2, 'diff': 2, 'addmonths': 2,
        'isoweek': 1, 'fromiso': 1, 'nth': 3, 'workdays': 2, 'holiday': 1}


def main():
    data = sys.stdin.read().split('\n')
    out = []
    holidays = set()
    for raw in data:
        toks = [t for t in raw.replace('\t', ' ').split(' ') if t]
        if not toks:
            continue
        cmd = toks[0]
        args = toks[1:]
        if cmd not in CMDS or len(args) != CMDS[cmd]:
            out.append('ERROR bad query')
            continue
        try:
            if cmd == 'valid':
                out.append('YES' if parse_date(args[0]) is not None else 'NO')
            elif cmd == 'weekday':
                o = get_ord(args[0])
                out.append(DAYNAMES[o % 7])
            elif cmd == 'add':
                o0 = get_ord(args[0])
                n = get_num(args[1])
                o = o0 + n
                if o < 0 or o > MAXORD:
                    raise Err('out of range')
                out.append(fmt(*ord_to_ymd(o)))
            elif cmd == 'diff':
                o1 = get_ord(args[0])
                o2 = get_ord(args[1])
                out.append(str(o2 - o1))
            elif cmd == 'addmonths':
                y, m, d = get_date(args[0])
                n = get_num(args[1])
                total = y * 12 + (m - 1) + n
                ny = total // 12
                nm = total % 12 + 1
                if ny < 1 or ny > 9999:
                    raise Err('out of range')
                nd = min(d, mlen(ny, nm))
                out.append(fmt(ny, nm, nd))
            elif cmd == 'isoweek':
                o = get_ord(args[0])
                wd = o % 7
                T = o - wd + 3
                Y, _, _ = ord_to_ymd(T)
                week = (T - dby(Y)) // 7 + 1
                out.append("%04d-W%02d-%d" % (Y, week, wd + 1))
            elif cmd == 'fromiso':
                y, w, dd = get_week(args[0])
                J4 = dby(y) + 3
                wj = J4 % 7
                mon1 = J4 - wj
                target = mon1 + (w - 1) * 7 + (dd - 1)
                if target < 0 or target > MAXORD:
                    raise Err('out of range')
                out.append(fmt(*ord_to_ymd(target)))
            elif cmd == 'nth':
                K = get_count(args[0])
                wdi = get_wd(args[1])
                y, m = get_month(args[2])
                L = mlen(y, m)
                first = ymd_to_ord(y, m, 1)
                wf = first % 7
                d1 = 1 + (wdi - wf) % 7
                if K > 0:
                    day = d1 + 7 * (K - 1)
                    if day > L:
                        out.append('NONE')
                    else:
                        out.append(fmt(y, m, day))
                else:
                    k = -K
                    cnt = (L - d1) // 7 + 1
                    if k > cnt:
                        out.append('NONE')
                    else:
                        day = d1 + 7 * (cnt - k)
                        out.append(fmt(y, m, day))
            elif cmd == 'workdays':
                o1 = get_ord(args[0])
                o2 = get_ord(args[1])
                lo, hi = min(o1, o2), max(o1, o2)
                total = weekdays_upto(hi) - weekdays_upto(lo - 1)
                for h in holidays:
                    if lo <= h <= hi and h % 7 < 5:
                        total -= 1
                out.append(str(total))
            elif cmd == 'holiday':
                o = get_ord(args[0])
                holidays.add(o)
                out.append('OK')
        except Err as e:
            out.append('ERROR ' + str(e))

    if out:
        sys.stdout.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
    sys.exit(0)
```