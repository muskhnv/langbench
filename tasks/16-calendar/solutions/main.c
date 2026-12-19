#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Dates are day numbers: 0001-01-01 is day 0 (a Monday), so n % 7 is the
 * weekday with 0 = Monday. */

#define MAX_DAY 3652058L /* 9999-12-31 */

static const char *const E_QUERY = "ERROR bad query";
static const char *const E_DATE = "ERROR invalid date";
static const char *const E_NUMBER = "ERROR bad number";
static const char *const E_WEEKDAY = "ERROR bad weekday";
static const char *const E_RANGE = "ERROR out of range";

static const char *const WD_SHORT[7] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
static const char *const WD_LONG[7] = {"Monday", "Tuesday", "Wednesday", "Thursday",
                                       "Friday", "Saturday", "Sunday"};

static int is_leap(long y) { return y % 4 == 0 && (y % 100 != 0 || y % 400 == 0); }

static int month_len(long y, int m) {
    static const int len[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    return m == 2 && is_leap(y) ? 29 : len[m - 1];
}

/* Day number of January 1 of year y. */
static long year_start(long y) {
    long p = y - 1;
    return p * 365 + p / 4 - p / 100 + p / 400;
}

static long to_days(long y, int m, int d) {
    long n = year_start(y);
    for (int i = 1; i < m; i++) n += month_len(y, i);
    return n + d - 1;
}

static void from_days(long n, long *y, int *m, int *d) {
    long yy = n * 400 / 146097 + 1; /* within one of the true year */
    while (year_start(yy) > n) yy--;
    while (year_start(yy + 1) <= n) yy++;
    long r = n - year_start(yy);
    int mm = 1;
    while (r >= month_len(yy, mm)) r -= month_len(yy, mm++);
    *y = yy;
    *m = mm;
    *d = (int)r + 1;
}

static int is_digit(char c) { return c >= '0' && c <= '9'; }

/* Checks tok against a pattern where '9' means any digit and other
 * characters must match literally. */
static int matches(const char *tok, const char *pattern) {
    if (strlen(tok) != strlen(pattern)) return 0;
    for (; *pattern; tok++, pattern++)
        if (*pattern == '9' ? !is_digit(*tok) : *tok != *pattern) return 0;
    return 1;
}

static int num_at(const char *s, int len) {
    int v = 0;
    for (int i = 0; i < len; i++) v = v * 10 + (s[i] - '0');
    return v;
}

static int parse_date(const char *tok, long *out) {
    if (!matches(tok, "9999-99-99")) return 0;
    int y = num_at(tok, 4), m = num_at(tok + 5, 2), d = num_at(tok + 8, 2);
    if (y < 1 || m < 1 || m > 12 || d < 1 || d > month_len(y, m)) return 0;
    *out = to_days(y, m, d);
    return 1;
}

static int parse_number(const char *tok, long *out) {
    const char *p = tok + (tok[0] == '-');
    size_t n = strlen(p);
    if (n < 1 || n > 7) return 0;
    long v = 0;
    for (; *p; p++) {
        if (!is_digit(*p)) return 0;
        v = v * 10 + (*p - '0');
    }
    *out = tok[0] == '-' ? -v : v;
    return 1;
}

static int parse_count(const char *tok, int *out) {
    const char *p = tok + (tok[0] == '-');
    if (p[0] < '1' || p[0] > '5' || p[1] != '\0') return 0;
    *out = tok[0] == '-' ? -(p[0] - '0') : p[0] - '0';
    return 1;
}

static int parse_weekday(const char *tok, int *out) {
    for (int i = 0; i < 7; i++)
        if (strcmp(tok, WD_SHORT[i]) == 0) {
            *out = i;
            return 1;
        }
    return 0;
}

static int iso_weeks(long y) {
    int jan1 = (int)(year_start(y) % 7);
    return jan1 == 3 || (jan1 == 2 && is_leap(y)) ? 53 : 52;
}

/* Formats day n into buf, or returns the range error. */
static const char *format_date(long n, char *buf) {
    if (n < 0 || n > MAX_DAY) return E_RANGE;
    long y;
    int m, d;
    from_days(n, &y, &m, &d);
    sprintf(buf, "%04ld-%02d-%02d", y, m, d);
    return buf;
}

/* Number of Monday-to-Friday days among day numbers 0 .. n-1. */
static long weekdays_before(long n) {
    long r = n % 7;
    return n / 7 * 5 + (r < 5 ? r : 5);
}

/* Holidays: sorted, distinct, Monday-to-Friday only. */
static long holidays[4096];
static size_t n_holidays;

/* Index of the first holiday >= n. */
static size_t lower_bound(long n) {
    size_t lo = 0, hi = n_holidays;
    while (lo < hi) {
        size_t mid = (lo + hi) / 2;
        if (holidays[mid] < n) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

static void add_holiday(long n) {
    if (n % 7 >= 5) return;
    size_t i = lower_bound(n);
    if (i < n_holidays && holidays[i] == n) return;
    memmove(holidays + i + 1, holidays + i, (n_holidays - i) * sizeof holidays[0]);
    holidays[i] = n;
    n_holidays++;
}

static const char *cmd_addmonths(long n, long k, char *buf) {
    long y;
    int m, d;
    from_days(n, &y, &m, &d);
    long idx = y * 12 + (m - 1) + k; /* months since 0000-01 */
    if (idx < 12 || idx >= 10000 * 12) return E_RANGE;
    long ny = idx / 12;
    int nm = (int)(idx % 12) + 1;
    int len = month_len(ny, nm);
    return format_date(to_days(ny, nm, d < len ? d : len), buf);
}

static const char *cmd_isoweek(long n, char *buf) {
    int wd = (int)(n % 7);
    long thu = n - wd + 3;
    long ty;
    int tm, td;
    from_days(thu, &ty, &tm, &td);
    long week = (thu - year_start(ty)) / 7 + 1;
    sprintf(buf, "%04ld-W%02ld-%d", ty, week, wd + 1);
    return buf;
}

static const char *cmd_fromiso(const char *tok, char *buf) {
    if (!matches(tok, "9999-W99-9")) return E_DATE;
    int y = num_at(tok, 4), w = num_at(tok + 6, 2), d = tok[9] - '0';
    if (y < 1 || d < 1 || d > 7 || w < 1 || w > iso_weeks(y)) return E_DATE;
    long jan4 = year_start(y) + 3;
    long week1 = jan4 - jan4 % 7; /* Monday of the week containing January 4 */
    return format_date(week1 + (long)(w - 1) * 7 + d - 1, buf);
}

static const char *cmd_nth(char **args, char *buf) {
    int k, wd;
    if (!parse_count(args[0], &k)) return E_NUMBER;
    if (!parse_weekday(args[1], &wd)) return E_WEEKDAY;
    if (!matches(args[2], "9999-99")) return E_DATE;
    int y = num_at(args[2], 4), m = num_at(args[2] + 5, 2);
    if (y < 1 || m < 1 || m > 12) return E_DATE;
    long first = to_days(y, m, 1), last = first + month_len(y, m) - 1;
    long n;
    if (k > 0) n = first + (wd - first % 7 + 7) % 7 + (long)(k - 1) * 7;
    else n = last - (last % 7 - wd + 7) % 7 + (long)(k + 1) * 7;
    return n < first || n > last ? "NONE" : format_date(n, buf);
}

static const char *cmd_workdays(long a, long b, char *buf) {
    if (a > b) {
        long t = a;
        a = b;
        b = t;
    }
    long count = weekdays_before(b + 1) - weekdays_before(a);
    count -= (long)(lower_bound(b + 1) - lower_bound(a));
    sprintf(buf, "%ld", count);
    return buf;
}

/* Runs one query; the result is a constant string or written into buf. */
static const char *run(char **tok, int ntok, char *buf) {
    static const struct {
        const char *name;
        int arity;
    } commands[] = {
        {"valid", 1},   {"weekday", 1}, {"add", 2},     {"diff", 2},     {"addmonths", 2},
        {"isoweek", 1}, {"fromiso", 1}, {"nth", 3},     {"workdays", 2}, {"holiday", 1},
    };
    const char *cmd = tok[0];
    char **args = tok + 1;
    int found = 0;
    for (size_t i = 0; i < sizeof commands / sizeof commands[0]; i++)
        if (strcmp(cmd, commands[i].name) == 0) found = commands[i].arity == ntok - 1;
    if (!found) return E_QUERY;

    long a, b;
    if (strcmp(cmd, "valid") == 0) return parse_date(args[0], &a) ? "YES" : "NO";
    if (strcmp(cmd, "fromiso") == 0) return cmd_fromiso(args[0], buf);
    if (strcmp(cmd, "nth") == 0) return cmd_nth(args, buf);

    /* All remaining commands start with a date. */
    if (!parse_date(args[0], &a)) return E_DATE;
    if (strcmp(cmd, "weekday") == 0) return WD_LONG[a % 7];
    if (strcmp(cmd, "isoweek") == 0) return cmd_isoweek(a, buf);
    if (strcmp(cmd, "holiday") == 0) {
        add_holiday(a);
        return "OK";
    }
    if (strcmp(cmd, "add") == 0) {
        if (!parse_number(args[1], &b)) return E_NUMBER;
        return format_date(a + b, buf);
    }
    if (strcmp(cmd, "addmonths") == 0) {
        if (!parse_number(args[1], &b)) return E_NUMBER;
        return cmd_addmonths(a, b, buf);
    }
    if (!parse_date(args[1], &b)) return E_DATE;
    if (strcmp(cmd, "diff") == 0) {
        sprintf(buf, "%ld", b - a);
        return buf;
    }
    return cmd_workdays(a, b, buf);
}

static char *read_all(size_t *len) {
    size_t cap = 1 << 16, n = 0, r;
    char *buf = malloc(cap + 1);
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            buf = realloc(buf, cap + 1);
        }
    }
    buf[n] = '\0';
    *len = n;
    return buf;
}

int main(void) {
    size_t len;
    char *data = read_all(&len);
    char *line = data;
    while (line < data + len) {
        char *nl = strchr(line, '\n');
        if (nl) *nl = '\0';

        /* Split in place. No command takes more than three arguments, so
         * only the first four tokens are kept; ntok still counts them all. */
        char *tok[4];
        int ntok = 0;
        for (char *t = strtok(line, " \t"); t; t = strtok(NULL, " \t")) {
            if (ntok < 4) tok[ntok] = t;
            ntok++;
        }
        if (ntok > 0) {
            char buf[32];
            puts(run(tok, ntok, buf));
        }

        if (!nl) break;
        line = nl + 1;
    }
    free(data);
    return 0;
}
