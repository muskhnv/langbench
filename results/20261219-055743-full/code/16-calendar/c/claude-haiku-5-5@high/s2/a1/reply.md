```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef long long ll;

static const char *WDN[] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
static const char *WDS[] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
static const int MD[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};

static ll MAXS;
static ll hol[4096];
static int nhol = 0;

static int isleap(ll y) {
    return (y % 4 == 0 && y % 100 != 0) || (y % 400 == 0);
}

static int mdays(ll y, int m) {
    if (m == 2 && isleap(y)) return 29;
    return MD[m - 1];
}

static ll dbefore(ll y) {
    ll p = y - 1;
    return p * 365 + p / 4 - p / 100 + p / 400;
}

static ll ser(ll y, int m, int d) {
    ll s = dbefore(y);
    for (int i = 1; i < m; i++) s += mdays(y, i);
    return s + d - 1;
}

static void unser(ll n, int *Y, int *M, int *D) {
    ll cyc = n / 146097;
    ll r = n % 146097;
    ll y = 1 + 400 * cyc;
    while (1) {
        ll yl = isleap(y) ? 366 : 365;
        if (r < yl) break;
        r -= yl;
        y++;
    }
    int m = 1;
    while (1) {
        int ml = mdays(y, m);
        if (r < ml) break;
        r -= ml;
        m++;
    }
    *Y = (int)y;
    *M = m;
    *D = (int)r + 1;
}

static void fmt_date(ll s) {
    int y, m, d;
    unser(s, &y, &m, &d);
    printf("%04d-%02d-%02d\n", y, m, d);
}

static int isd(char c) { return c >= '0' && c <= '9'; }

static int numat(const char *t, int off, int len) {
    int v = 0;
    for (int i = 0; i < len; i++) v = v * 10 + (t[off + i] - '0');
    return v;
}

static int weeks_in_year(ll y) {
    ll j1 = ser(y, 1, 1) % 7;
    if (j1 == 3 || (isleap(y) && j1 == 2)) return 53;
    return 52;
}

static int parse_date(const char *t, ll *out) {
    if (strlen(t) != 10) return 0;
    for (int i = 0; i < 10; i++) {
        if (i == 4 || i == 7) {
            if (t[i] != '-') return 0;
        } else if (!isd(t[i])) return 0;
    }
    int y = numat(t, 0, 4), m = numat(t, 5, 2), d = numat(t, 8, 2);
    if (y < 1) return 0;
    if (m < 1 || m > 12) return 0;
    if (d < 1 || d > mdays(y, m)) return 0;
    *out = ser(y, m, d);
    return 1;
}

static int parse_month(const char *t, int *y, int *m) {
    if (strlen(t) != 7) return 0;
    for (int i = 0; i < 7; i++) {
        if (i == 4) {
            if (t[i] != '-') return 0;
        } else if (!isd(t[i])) return 0;
    }
    *y = numat(t, 0, 4);
    *m = numat(t, 5, 2);
    if (*y < 1) return 0;
    if (*m < 1 || *m > 12) return 0;
    return 1;
}

static int parse_isow(const char *t, int *y, int *w, int *d) {
    if (strlen(t) != 10) return 0;
    for (int i = 0; i < 10; i++) {
        if (i == 4) { if (t[i] != '-') return 0; }
        else if (i == 5) { if (t[i] != 'W') return 0; }
        else if (i == 8) { if (t[i] != '-') return 0; }
        else if (!isd(t[i])) return 0;
    }
    *y = numat(t, 0, 4);
    *w = numat(t, 6, 2);
    *d = numat(t, 9, 1);
    if (*y < 1) return 0;
    if (*d < 1 || *d > 7) return 0;
    if (*w < 1 || *w > weeks_in_year(*y)) return 0;
    return 1;
}

static int parse_num(const char *t, ll *v) {
    const char *p = t;
    int neg = 0;
    if (*p == '-') { neg = 1; p++; }
    size_t len = strlen(p);
    if (len < 1 || len > 7) return 0;
    ll val = 0;
    for (size_t i = 0; i < len; i++) {
        if (!isd(p[i])) return 0;
        val = val * 10 + (p[i] - '0');
    }
    *v = neg ? -val : val;
    return 1;
}

static int parse_count(const char *t, int *k) {
    static const char *opts[] = {"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"};
    static const int vals[] = {1, 2, 3, 4, 5, -1, -2, -3, -4, -5};
    for (int i = 0; i < 10; i++) {
        if (strcmp(t, opts[i]) == 0) { *k = vals[i]; return 1; }
    }
    return 0;
}

static int parse_wd(const char *t) {
    for (int i = 0; i < 7; i++) {
        if (strcmp(t, WDS[i]) == 0) return i;
    }
    return -1;
}

static ll countWeekdaysBefore(ll n) {
    return (n / 7) * 5 + ((n % 7) < 5 ? (n % 7) : 5);
}

static void process(char *s) {
    char *tok[32];
    int nt = 0;
    char *p = s;
    while (*p) {
        while (*p == ' ' || *p == '\t') p++;
        if (!*p) break;
        if (nt < 32) tok[nt] = p;
        nt++;
        while (*p && *p != ' ' && *p != '\t') p++;
        if (*p) { *p = '\0'; p++; }
    }
    if (nt == 0) return;

    const char *cmd = tok[0];
    int na = nt - 1;
    int expect = -1;
    if (strcmp(cmd, "valid") == 0) expect = 1;
    else if (strcmp(cmd, "weekday") == 0) expect = 1;
    else if (strcmp(cmd, "add") == 0) expect = 2;
    else if (strcmp(cmd, "diff") == 0) expect = 2;
    else if (strcmp(cmd, "addmonths") == 0) expect = 2;
    else if (strcmp(cmd, "isoweek") == 0) expect = 1;
    else if (strcmp(cmd, "fromiso") == 0) expect = 1;
    else if (strcmp(cmd, "nth") == 0) expect = 3;
    else if (strcmp(cmd, "workdays") == 0) expect = 2;
    else if (strcmp(cmd, "holiday") == 0) expect = 1;

    if (expect < 0 || na != expect || nt > 32) {
        printf("ERROR bad query\n");
        return;
    }

    ll s1, s2, n;
    if (strcmp(cmd, "valid") == 0) {
        printf(parse_date(tok[1], &s1) ? "YES\n" : "NO\n");
    } else if (strcmp(cmd, "weekday") == 0) {
        if (!parse_date(tok[1], &s1)) { printf("ERROR invalid date\n"); return; }
        printf("%s\n", WDN[s1 % 7]);
    } else if (strcmp(cmd, "add") == 0) {
        if (!parse_date(tok[1], &s1)) { printf("ERROR invalid date\n"); return; }
        if (!parse_num(tok[2], &n)) { printf("ERROR bad number\n"); return; }
        ll r = s1 + n;
        if (r < 0 || r > MAXS) { printf("ERROR out of range\n"); return; }
        fmt_date(r);
    } else if (strcmp(cmd, "diff") == 0) {
        if (!parse_date(tok[1], &s1) || !parse_date(tok[2], &s2)) { printf("ERROR invalid date\n"); return; }
        printf("%lld\n", s2 - s1);
    } else if (strcmp(cmd, "addmonths") == 0) {
        if (!parse_date(tok[1], &s1)) { printf("ERROR invalid date\n"); return; }
        if (!parse_num(tok[2], &n)) { printf("ERROR bad number\n"); return; }
        int Y, M, D;
        unser(s1, &Y, &M, &D);
        ll total = (ll)Y * 12 + (M - 1) + n;
        ll ty = total / 12;
        if (total % 12 < 0) ty--;
        int tm = (int)(total - ty * 12) + 1;
        if (ty < 1 || ty > 9999) { printf("ERROR out of range\n"); return; }
        int dd = D;
        int ml = mdays(ty, tm);
        if (dd > ml) dd = ml;
        fmt_date(ser(ty, tm, dd));
    } else if (strcmp(cmd, "isoweek") == 0) {
        if (!parse_date(tok[1], &s1)) { printf("ERROR invalid date\n"); return; }
        ll wd = s1 % 7;
        ll T = s1 - wd + 3;
        int ty, tmo, tdd;
        unser(T, &ty, &tmo, &tdd);
        ll t = T - ser(ty, 1, 1) + 1;
        ll week = 1 + (t - 1) / 7;
        printf("%04d-W%02lld-%lld\n", ty, week, wd + 1);
    } else if (strcmp(cmd, "fromiso") == 0) {
        int y, w, d;
        if (!parse_isow(tok[1], &y, &w, &d)) { printf("ERROR invalid date\n"); return; }
        ll jan4 = ser(y, 1, 4);
        ll mon1 = jan4 - jan4 % 7;
        ll target = mon1 + (ll)(w - 1) * 7 + (d - 1);
        if (target < 0 || target > MAXS) { printf("ERROR out of range\n"); return; }
        fmt_date(target);
    } else if (strcmp(cmd, "nth") == 0) {
        int k;
        if (!parse_count(tok[1], &k)) { printf("ERROR bad number\n"); return; }
        int wdi = parse_wd(tok[2]);
        if (wdi < 0) { printf("ERROR bad weekday\n"); return; }
        int my, mm;
        if (!parse_month(tok[3], &my, &mm)) { printf("ERROR invalid date\n"); return; }
        int L = mdays(my, mm);
        if (k > 0) {
            ll f = ser(my, mm, 1);
            ll fwd = f % 7;
            ll day = 1 + ((wdi - fwd + 7) % 7) + 7LL * (k - 1);
            if (day > L) { printf("NONE\n"); return; }
            fmt_date(ser(my, mm, (int)day));
        } else {
            int kk = -k;
            ll lastS = ser(my, mm, L);
            ll lwd = lastS % 7;
            ll off = (lwd - wdi + 7) % 7;
            ll day = L - off - 7LL * (kk - 1);
            if (day < 1) { printf("NONE\n"); return; }
            fmt_date(ser(my, mm, (int)day));
        }
    } else if (strcmp(cmd, "workdays") == 0) {
        ll a, b;
        if (!parse_date(tok[1], &a) || !parse_date(tok[2], &b)) { printf("ERROR invalid date\n"); return; }
        if (a > b) { ll t = a; a = b; b = t; }
        ll cnt = countWeekdaysBefore(b + 1) - countWeekdaysBefore(a);
        for (int i = 0; i < nhol; i++) {
            ll h = hol[i];
            if (h >= a && h <= b && (h % 7) < 5) cnt--;
        }
        printf("%lld\n", cnt);
    } else if (strcmp(cmd, "holiday") == 0) {
        if (!parse_date(tok[1], &s1)) { printf("ERROR invalid date\n"); return; }
        int found = 0;
        for (int i = 0; i < nhol; i++) if (hol[i] == s1) { found = 1; break; }
        if (!found && nhol < 4096) hol[nhol++] = s1;
        printf("OK\n");
    }
}

int main(void) {
    MAXS = ser(9999, 12, 31);
    size_t cap = 256, len = 0;
    char *line = malloc(cap);
    if (!line) return 1;
    int c;
    while ((c = getchar()) != EOF) {
        if (c == '\n') {
            line[len] = '\0';
            process(line);
            len = 0;
        } else {
            if (len + 2 >= cap) {
                cap *= 2;
                line = realloc(line, cap);
                if (!line) return 1;
            }
            line[len++] = (char)c;
        }
    }
    if (len > 0) {
        line[len] = '\0';
        process(line);
    }
    free(line);
    return 0;
}
```