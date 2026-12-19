import datetime
import random

MAXN = datetime.date(9999, 12, 31).toordinal()  # ordinal of 0001-01-01 is 1
EDGE_YEARS = [1, 2, 3, 4, 99, 100, 101, 399, 400, 401, 1582, 1600, 1700, 1899, 1900, 1970, 1992, 1999, 2000,
              2001, 2004, 2008, 2009, 2014, 2015, 2020, 2021, 2024, 2026, 2027, 2100, 2400, 9998, 9999]
BAD_DATES = ["2024-1-05", "2024-01-5", "2024/01/05", "20240105", "2024-01-05-", "-024-01-05", "+024-01-05",
             "2024-01-0a", "0000-06-15", "2023-02-29", "1900-02-29", "2100-02-29", "2024-04-31", "2024-00-10",
             "2024-13-01", "2024-01-00", "2024-01-32", "x", "10000-01-01", "2024-W01-1", "2024-01", "2024--01-01",
             "2024-6-1", "24-06-01", "0000-00-00", "9999-12-32", "2024-02-30"]
BAD_NUMBERS = ["+5", "--1", "1.0", "abc", "5-", "10000000", "-10000000", "0x10", "1e3", "-", "12345678", "+0"]
KS = ["1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"]
BAD_KS = ["0", "6", "-6", "+1", "01", "-0", "", "first", "1.0"]
WDS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
BAD_WDS = ["mon", "MON", "Monday", "Mo", "Thur", "Sat.", "7"]


def fmt(d: datetime.date) -> str:
    return f"{d.year:04d}-{d.month:02d}-{d.day:02d}"


def from_ord(n: int) -> str:
    return fmt(datetime.date.fromordinal(n))


def rdate(r: random.Random, bad: float = 0.04) -> str:
    x = r.random()
    if x < bad:
        return r.choice(BAD_DATES)
    if x < 0.45:
        return from_ord(r.randint(1, MAXN))
    if x < 0.6:  # near the ends of the range
        return from_ord(r.choice([r.randint(1, 800), r.randint(MAXN - 800, MAXN)]))
    if x < 0.75:  # around new year (ISO week edges)
        y = r.randint(1, 9999)
        base = datetime.date(y, 12, 31).toordinal() if y < 9999 or r.random() < 0.5 else datetime.date(y, 1, 1).toordinal()
        return from_ord(max(1, min(MAXN, base + r.randint(-6, 7))))
    y = r.choice(EDGE_YEARS) if r.random() < 0.7 else r.randint(1, 9999)
    m = r.choice([1, 2, 2, 2, 3, 12, r.randint(1, 12)])
    last = (datetime.date(y, m + 1, 1) - datetime.date(y, m, 1)).days if m < 12 else 31
    d = r.choice([1, 28, last, last, last - 1, r.randint(1, last)])
    return f"{y:04d}-{m:02d}-{d:02d}"


def rnum(r: random.Random, small: int, big: int, bad: float = 0.03) -> str:
    x = r.random()
    if x < bad:
        return r.choice(BAD_NUMBERS)
    if x < 0.5:
        n = r.randint(-small, small)
    elif x < 0.9:
        n = r.randint(-big, big)
    else:
        n = r.randint(-9999999, 9999999)
    s = str(n)
    if r.random() < 0.05 and len(s.lstrip("-")) < 7:
        s = ("-" if n < 0 else "") + "0" + s.lstrip("-")
    return s


def iso_token(r: random.Random) -> str:
    x = r.random()
    if x < 0.05:
        return r.choice(["2020-w53-4", "2020-W1-1", "2020W53-4", "2020-W53-04", "2020-W53", "2020-53-4", "0000-W01-1",
                         "2020-W00-1", "2020-W01-0", "2020-W01-8", "9999-W53-1", "10000-W01-1", "2020-W5a-1"])
    if x < 0.5:
        d = datetime.date.fromordinal(r.randint(1, MAXN))
        y, w, wd = d.isocalendar()
        if r.random() < 0.5:
            w = r.choice([52, 53, 53, 1])
        return f"{y:04d}-W{w:02d}-{wd}"
    y = r.choice(EDGE_YEARS) if r.random() < 0.5 else r.randint(1, 9999)
    w = r.choice([1, 52, 53, 53, r.randint(1, 53)])
    return f"{y:04d}-W{w:02d}-{r.randint(1, 7)}"


def month_token(r: random.Random) -> str:
    if r.random() < 0.04:
        return r.choice(["2024-2", "2024-13", "0000-05", "2024-00", "2024-02-01", "202402", "2024/02", "x"])
    y = r.choice(EDGE_YEARS) if r.random() < 0.5 else r.randint(1, 9999)
    return f"{y:04d}-{r.choice([2, 2, r.randint(1, 12)]):02d}"


def near(r: random.Random, a: str, span: int) -> str:
    try:
        n = datetime.date(int(a[:4]), int(a[5:7]), int(a[8:10])).toordinal()
    except ValueError:
        return rdate(r)
    return from_ord(max(1, min(MAXN, n + r.randint(-span, span))))


def query(r: random.Random, holidays: list[str]) -> str:
    x = r.random()
    if x < 0.08:
        return f"valid {rdate(r, 0.4)}"
    if x < 0.16:
        return f"weekday {rdate(r)}"
    if x < 0.28:
        d = rdate(r)
        if r.random() < 0.1:  # aim at the edges of the range
            n = 1
            try:
                n = datetime.date(int(d[:4]), int(d[5:7]), int(d[8:10])).toordinal()
            except ValueError:
                pass
            return f"add {d} {r.choice([MAXN - n, MAXN - n + 1, 1 - n, -n])}"
        return f"add {d} {rnum(r, 400, 4000000)}"
    if x < 0.38:
        a = rdate(r)
        return f"diff {a} {near(r, a, 500) if r.random() < 0.4 else rdate(r)}"
    if x < 0.50:
        return f"addmonths {rdate(r)} {rnum(r, 30, 120000)}"
    if x < 0.60:
        return f"isoweek {rdate(r)}"
    if x < 0.70:
        return f"fromiso {iso_token(r)}"
    if x < 0.80:
        k = r.choice(BAD_KS) if r.random() < 0.03 else r.choice(KS)
        w = r.choice(BAD_WDS) if r.random() < 0.03 else r.choice(WDS)
        return f"nth {k} {w} {month_token(r)}"
    if x < 0.93:
        if holidays and r.random() < 0.6:
            a = r.choice(holidays)
            return f"workdays {near(r, a, 40)} {near(r, a, 400)}"
        a = rdate(r)
        return f"workdays {a} {near(r, a, 60) if r.random() < 0.5 else rdate(r)}"
    if holidays and r.random() < 0.3:
        h = r.choice(holidays)  # duplicate, or close to an existing one
        h = h if r.random() < 0.5 else near(r, h, 10)
    else:
        h = rdate(r)
    holidays.append(h)
    return f"holiday {h}"


def noise(r: random.Random, q: str) -> str:
    x = r.random()
    if x < 0.03:
        return q + " extra"
    if x < 0.05:
        return q.split(" ")[0] + (" " + q.split(" ")[1] if " " in q and r.random() < 0.5 and q.count(" ") > 1 else "")
    if x < 0.07:
        return r.choice(["Valid", "WEEKDAY", "Add", "sub", "isoWeek", "date", "today"]) + q[q.find(" "):]
    if x < 0.09:
        return r.choice(["", "   ", "\t"])
    if x < 0.15:
        return r.choice(["  ", "\t", ""]) + q.replace(" ", r.choice(["  ", "\t", " \t "])) + r.choice(["  ", "\t", ""])
    return q


def batch(r: random.Random, n: int) -> str:
    holidays: list[str] = []
    return "".join(noise(r, query(r, holidays)) + "\n" for _ in range(n))


def stress(r: random.Random, n: int) -> str:
    """Queries whose two dates (or date and result) are thousands of years apart."""
    lo = lambda: from_ord(r.randint(1, 200 * 365))  # noqa: E731
    hi = lambda: from_ord(r.randint(MAXN - 200 * 365, MAXN))  # noqa: E731
    lines = []
    for _ in range(n):
        x = r.random()
        a, b = (lo(), hi()) if r.random() < 0.5 else (hi(), lo())
        if x < 0.35:
            lines.append(f"diff {a} {b}")
        elif x < 0.6:
            lines.append(f"workdays {a} {b}")
        elif x < 0.8:
            lines.append(f"add {a} {r.randint(3500000, 3652058) * (1 if a < b else -1)}")
        elif x < 0.9:
            lines.append(f"holiday {from_ord(r.randint(MAXN - 400 * 365, MAXN))}")
        else:
            lines.append(f"weekday {hi()}")
    return "".join(ln + "\n" for ln in lines)



def cases() -> list[str]:
    r = random.Random(1616)
    cs = [
        # valid: well-formedness and leap years
        "valid 2024-02-29\nvalid 2023-02-29\nvalid 1900-02-29\nvalid 2000-02-29\nvalid 2100-02-29\nvalid 0004-02-29\n"
        "valid 0100-02-29\nvalid 0400-02-29\nvalid 0001-01-01\nvalid 9999-12-31\nvalid 0000-01-01\nvalid 0000-12-31\n"
        "valid 10000-01-01\nvalid 2024-04-30\nvalid 2024-04-31\nvalid 2024-13-01\nvalid 2024-00-10\nvalid 2024-01-00\n"
        "valid 2024-01-32\nvalid 2024-12-31\n",
        "valid 2024-1-05\nvalid 2024-01-5\nvalid 2024/01/05\nvalid 20240105\nvalid 2024-01\nvalid 2024-01-05x\n"
        "valid +024-01-05\nvalid -024-01-05\nvalid 2024-W01-1\nvalid abc\nvalid 2024-0a-05\nvalid 02024-01-05\n"
        "valid 2024-01-005\nvalid 0999-09-09\n",
        # weekday
        "weekday 0001-01-01\nweekday 0001-01-07\nweekday 0001-01-08\nweekday 2000-01-01\nweekday 1970-01-01\n"
        "weekday 2024-02-29\nweekday 1900-03-01\nweekday 1582-10-04\nweekday 1582-10-15\nweekday 9999-12-31\n"
        "weekday 2023-02-29\nweekday 2024-1-1\n",
        # add
        "add 2024-02-28 1\nadd 2023-02-28 1\nadd 1900-02-28 1\nadd 2000-02-28 1\nadd 2024-03-01 -1\nadd 1900-03-01 -1\n"
        "add 2024-12-31 1\nadd 2025-01-01 -1\nadd 2024-01-01 366\nadd 2023-01-01 365\nadd 2024-01-01 -0\n"
        "add 2024-01-01 0000010\nadd 2024-01-01 -0000010\n",
        "add 9999-12-31 0\nadd 9999-12-31 1\nadd 0001-01-01 -1\nadd 0001-01-01 3652058\nadd 0001-01-01 3652059\n"
        "add 9999-12-31 -3652058\nadd 9999-12-31 -3652059\nadd 2024-01-01 9999999\nadd 2024-01-01 -9999999\n",
        "add 2024-01-01 +5\nadd 2024-01-01 10000000\nadd 2024-01-01 --1\nadd 2024-01-01 1.5\nadd 2024-01-01 -\n"
        "add 2024-13-01 x\nadd 2024-01-01\nadd 2024-01-01 1 2\nadd 2023-02-29 5\nadd 2024-01-01 0x10\n",
        # diff
        "diff 2024-01-01 2024-01-31\ndiff 2024-01-31 2024-01-01\ndiff 2024-03-01 2024-03-01\ndiff 2024-02-28 2024-03-01\n"
        "diff 2023-02-28 2023-03-01\ndiff 1900-02-28 1900-03-01\ndiff 2000-02-28 2000-03-01\n"
        "diff 0001-01-01 9999-12-31\ndiff 9999-12-31 0001-01-01\ndiff 1900-01-01 2000-01-01\n"
        "diff 2023-02-29 2024-01-01\ndiff 2024-01-01 2023-02-29\ndiff 2024-01-01\n",
        # addmonths
        "addmonths 2024-01-31 1\naddmonths 2023-01-31 1\naddmonths 1900-01-31 1\naddmonths 2000-01-31 1\n"
        "addmonths 2024-03-31 -1\naddmonths 2024-03-31 1\naddmonths 2024-01-31 2\naddmonths 2024-02-29 12\n"
        "addmonths 2024-02-29 48\naddmonths 2024-12-15 1\naddmonths 2024-01-15 -1\naddmonths 2024-05-31 -12\n"
        "addmonths 2024-08-31 -6\naddmonths 2024-01-10 0\n",
        "addmonths 9999-12-31 1\naddmonths 0001-01-31 -1\naddmonths 9999-11-30 1\naddmonths 0001-12-31 -11\n"
        "addmonths 0001-01-01 119987\naddmonths 0001-01-01 119988\naddmonths 9999-12-01 -119987\n"
        "addmonths 9999-12-01 -119988\naddmonths 2024-01-01 9999999\naddmonths 2024-01-01 -9999999\n"
        "addmonths 2024-01-01 +1\naddmonths 2024-02-30 1\naddmonths 2024-01-31 -0000001\n",
        # isoweek
        "isoweek 2024-01-01\nisoweek 2023-01-01\nisoweek 2020-12-31\nisoweek 2021-01-01\nisoweek 2021-01-03\n"
        "isoweek 2021-01-04\nisoweek 2019-12-30\nisoweek 2008-12-29\nisoweek 2015-12-31\nisoweek 2016-01-03\n"
        "isoweek 2014-12-29\nisoweek 2026-12-31\nisoweek 2027-01-03\nisoweek 2027-01-04\nisoweek 0001-01-01\n"
        "isoweek 9999-12-31\nisoweek 2004-12-31\nisoweek 1992-12-31\nisoweek 2010-01-03\nisoweek 2024-12-30\n",
        # fromiso
        "fromiso 2020-W53-4\nfromiso 2020-W53-5\nfromiso 2021-W53-1\nfromiso 2014-W53-1\nfromiso 2015-W53-7\n"
        "fromiso 2020-W01-1\nfromiso 0001-W01-1\nfromiso 9999-W52-5\nfromiso 9999-W52-6\nfromiso 9999-W53-1\n"
        "fromiso 2026-W53-7\nfromiso 2009-W01-1\nfromiso 1992-W53-1\nfromiso 2004-W53-7\nfromiso 2024-W01-1\n",
        "fromiso 0000-W01-1\nfromiso 2020-W00-1\nfromiso 2020-W01-0\nfromiso 2020-W01-8\nfromiso 2020-w01-1\n"
        "fromiso 2020-W1-1\nfromiso 2020W011\nfromiso 2020-W01-01\nfromiso 2020-W54-1\nfromiso 2020-01-01\n"
        "fromiso 2020-W01\n",
        # nth
        "nth 3 Mon 2024-02\nnth -1 Fri 2024-02\nnth 5 Thu 2024-02\nnth 5 Fri 2024-02\nnth 5 Sun 2023-02\n"
        "nth 1 Thu 2024-02\nnth -5 Thu 2024-02\nnth -5 Fri 2024-02\nnth 5 Tue 2000-02\nnth 5 Thu 1900-02\n"
        "nth -1 Fri 9999-12\nnth 1 Mon 0001-01\nnth 5 Fri 9999-12\nnth -1 Sun 9999-12\nnth 2 Sat 2024-06\n"
        "nth -2 Wed 2024-07\nnth 4 Sun 2024-03\n",
        "nth 0 Mon 2024-02\nnth 6 Mon 2024-02\nnth +1 Mon 2024-02\nnth 01 Mon 2024-02\nnth -0 Mon 2024-02\n"
        "nth 1 mon 2024-02\nnth 1 Monday 2024-02\nnth 1 Mon 2024-2\nnth 1 Mon 2024-13\nnth 1 Mon 0000-01\n"
        "nth 1 Mon 2024-02-01\nnth 0 xyz 2024-13\nnth 1 xyz 2024-13\nnth 1 Mon\nnth -6 Sun 2024-00\n",
        # workdays
        "workdays 2024-01-01 2024-01-07\nworkdays 2024-01-06 2024-01-07\nworkdays 2024-01-01 2024-01-01\n"
        "workdays 2024-01-06 2024-01-06\nworkdays 2024-01-07 2024-01-01\nworkdays 2024-01-05 2024-01-08\n"
        "workdays 2024-02-26 2024-03-04\nworkdays 0001-01-01 9999-12-31\nworkdays 9999-12-31 0001-01-01\n"
        "workdays 2024-01-01 2024-12-31\nworkdays 2023-02-29 2024-01-01\nworkdays 2024-01-01 2024-13-01\n",
        # holidays: only later queries, duplicates, weekends, endpoints
        "workdays 2024-12-23 2024-12-31\nholiday 2024-12-25\nworkdays 2024-12-23 2024-12-31\nholiday 2024-12-25\n"
        "workdays 2024-12-23 2024-12-31\nholiday 2024-12-28\nworkdays 2024-12-23 2024-12-31\nholiday 2024-12-31\n"
        "workdays 2024-12-31 2024-12-23\nworkdays 2024-12-25 2024-12-25\nworkdays 2024-12-26 2024-12-26\n"
        "holiday 2024-12-23\nworkdays 2024-12-23 2024-12-31\nworkdays 2024-12-24 2024-12-30\nholiday 2024-02-30\n"
        "holiday\nworkdays 2024-12-28 2024-12-29\nholiday 2024-12-29\nworkdays 2024-12-28 2024-12-29\n",
        # parsing: whitespace, blank lines, unknown commands, arity
        "\n   \n\t\n  weekday\t2024-01-01  \nVALID 2024-01-01\nValid 2024-01-01\nweekday\nweekday 2024-01-01 2024-01-02\n"
        "today\n\tdiff   2024-01-01 \t 2024-01-02\nsub 2024-01-01 1\nnth 1 Mon 2024-01 x\nholiday 2024-01-01 2024-01-02\n",
    ]
    for n in [60, 300, 1000, 3000]:
        cs.append(batch(r, n))
    cs.append(stress(r, 3000))
    return cs
