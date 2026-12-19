# Plausible model mistakes; each is an exact text replacement in reference.py.
MUTANTS = [
    ('Julian leap rule (every 4th year)', [
        ('return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)',
         'return y % 4 == 0'),
        ('return p * 365 + p // 4 - p // 100 + p // 400',
         'return p * 365 + p // 4'),
    ]),
    ('0001-01-01 taken as a Sunday', [
        ('WD_LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]',
         'WD_LONG = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]'),
    ]),
    ('year 0000 accepted', [
        ('if not (1 <= y <= 9999 and 1 <= m <= 12 and 1 <= d <= dim(y, m)):',
         'if not (0 <= y <= 9999 and 1 <= m <= 12 and 1 <= d <= dim(y, m)):'),
    ]),
    ('one-digit month and day accepted', [
        ('DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")',
         'DATE = re.compile(r"[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}")'),
        ('y, m, d = int(tok[0:4]), int(tok[5:7]), int(tok[8:10])',
         'y, m, d = map(int, tok.split("-"))'),
    ]),
    ('addmonths overflows into next month instead of clamping', [
        ('return fmt(to_num(ny, nm, min(d, dim(ny, nm))))',
         'return fmt(to_num(ny, nm, 1) + d - 1)'),
    ]),
    ('ISO week counted from January 1 of the calendar year', [
        ('thu = n - wd + 3',
         'thu = n'),
    ]),
    ('W53 accepted in every year', [
        ('1 <= w <= iso_weeks(y)',
         '1 <= w <= 53'),
    ]),
    ('nth spills into the next month instead of NONE', [
        ('return fmt(n) if first <= n <= last else "NONE"',
         'return fmt(n) if first <= n else "NONE"'),
    ]),
    ('workdays range half-open', [
        ('weekdays_before(hi + 1) - weekdays_before(lo)',
         'weekdays_before(hi) - weekdays_before(lo)'),
    ]),
    ('workdays negative when D1 > D2', [
        ('lo, hi = min(a, b), max(a, b)',
         'lo, hi = a, b'),
    ]),
    ('weekend holidays subtracted', [
        ('if n % 7 < 5 and (i == len(holidays) or holidays[i] != n):',
         'if i == len(holidays) or holidays[i] != n:'),
    ]),
    ('duplicate holidays counted twice', [
        ('if n % 7 < 5 and (i == len(holidays) or holidays[i] != n):',
         'if n % 7 < 5:'),
    ]),
]
