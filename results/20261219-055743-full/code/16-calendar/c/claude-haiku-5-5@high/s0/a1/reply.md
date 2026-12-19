```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAXT 64

static const int mdays[12] = {31,28,31,30,31,30,31,31,30,31,30,31};
static const int cum[12] = {0,31,59,90,120,151,181,212,243,273,304,334};
static const char *full_names[7] = {"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
static const char *short_names[7] = {"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};

static long *hol = NULL;
static long nhol = 0, hcap = 0;

static int isLeap(long y) {
    return (y % 4 == 0 && y % 100 != 0) || (y % 400 == 0);
}

static long mlen(long y, long m) {
    if (m == 2) return isLeap(y) ? 29 : 28;
    return mdays[m - 1];
}

static long daysBefore(long y) {
    long p = y - 1;
    return p * 365 + p / 4 - p / 100 + p / 400;
}

static long dayIdx(long y, long m, long d) {
    return daysBefore(y) + cum[m - 1] + ((m > 2 && isLeap(y)) ? 1 : 0) + d - 1;
}

static long yearStart(long y) {
    return dayIdx(y, 1, 1);
}

static long MAXI;

static void civil(long n, long *Y, long *M, long *D) {
    long y = (long)((double)n / 365.2425) + 1;
    if (y < 1) y = 1;
    if (y > 9999) y = 9999;
    while (y > 1 && yearStart(y) > n) y--;
    while (y < 9999 && yearStart(y + 1) <= n) y++;
    long doy = n - yearStart(y);
    long m;
    for (m = 1; m <= 12; m++) {
        long L = mlen(y, m);
        if (doy < L) break;
        doy -= L;
    }
    *Y = y;
    *M = m;
    *D = doy + 1;
}

static long weeksIn(long y) {
    long wd1 = yearStart(y) % 7;
    int leap = isLeap(y);
    if (wd1 == 3 || (leap && wd1 == 2)) return 53;
    return 52;
}

static int isd(char c) {
    return c >= '0' && c <= '9';
}

static int parseDate(const char *s, long *y, long *m, long *d) {
    if (strlen(s) != 10) return 0;
    if (s[4] != '-' || s[7] != '-') return 0;
    if (!isd(s[0]) || !isd(s[1]) || !isd(s[2]) || !isd(s[3])) return 0;
    if (!isd(s[5]) || !isd(s[6]) || !isd(s[8]) || !isd(s[9])) return 0;
    long Y = (s[0]-'0')*1000 + (s[1]-'0')*100 + (s[2]-'0')*10 + (s[3]-'0');
    long M = (s[5]-'0')*10 + (s[6]-'0');
    long D = (s[8]-'0')*10 + (s[9]-'0');
    if (Y < 1) return 0;
    if (M < 1 || M > 12) return 0;
    if (D < 1 || D > mlen(Y, M)) return 0;
    *y = Y; *m = M; *d = D;
    return 1;
}

static int parseMonth(const char *s, long *y, long *m) {
    if (strlen(s) != 7) return 0;
    if (s[4] != '-') return 0;
    if (!isd(s[0]) || !isd(s[1]) || !isd(s[2]) || !isd(s[3])) return 0;
    if (!isd(s[5]) || !isd(s[6])) return 0;
    long Y = (s[0]-'0')*1000 + (s[1]-'0')*100 + (s[2]-'0')*10 + (s[3]-'0');
    long M = (s[5]-'0')*10 + (s[6]-'0');
    if (Y < 1) return 0;
    if (M < 1 || M > 12) return 0;
    *y = Y; *m = M;
    return 1;
}

static int parseWeek(const char *s, long *y, long *w, long *d) {
    if (strlen(s) != 10) return 0;
    if (s[4] != '-' || s[5] != 'W' || s[8] != '-') return 0;
    if (!isd(s[0]) || !isd(s[1]) || !isd(s[2]) || !isd(s[3])) return 0;
    if (!isd(s[6]) || !isd(s[7]) || !isd(s[9])) return 0;
    long Y = (s[0]-'0')*1000 + (s[1]-'0')*100 + (s[2]-'0')*10 + (s[3]-'0');
    long W = (s[6]-'0')*10 + (s[7]-'0');
    long D = s[9] - '0';
    if (Y < 1) return 0;
    if (W < 1 || W > weeksIn(Y)) return 0;
    if (D < 1 || D > 7) return 0;
    *y = Y; *w = W; *d = D;
    return 1;
}

static int parseNum(const char *s, long *v) {
    const char *p = s;
    int neg = 0;
    if (*p == '-') { neg = 1; p++; }
    size_t n = strlen(p);
    if (n < 1 || n > 7) return 0;
    long x = 0;
    for (size_t i = 0; i < n; i++) {
        if (!isd(p[i])) return 0;
        x = x * 10 + (p[i] - '0');
    }
    *v = neg ? -x : x;
    return 1;
}

static int parseCount(const char *s, long *v) {
    static const char *opts[10] = {"1","2","3","4","5","-1","-2","-3","-4","-5"};
    static const long vals[10] = {1,2,3,4,5,-1,-2,-3,-4,-5};
    for (int i = 0; i < 10; i++) {
        if (strcmp(s, opts[i]) == 0) {
            *v = vals[i];
            return 1;
        }
    }
    return 0;
}

static int parseWD(const char *s, long *v) {
    for (int i = 0; i < 7; i++) {
        if (strcmp(s, short_names[i]) == 0) {
            *v = i;
            return 1;
        }
    }
    return 0;
}

static void printDate(long idx) {
    long Y, M, D;
    civil(idx, &Y, &M, &D);
    printf("%04ld-%02ld-%02ld\n", Y, M, D);
}

static long wdCountPrefix(long n) {
    long r = n % 7;
    return (n / 7) * 5 + (r < 5 ? r : 5);
}

static int isHoliday(long idx) {
    for (long i = 0; i < nhol; i++) {
        if (hol[i] == idx) return 1;
    }
    return 0;
}

static void addHoliday(long idx) {
    if (isHoliday(idx)) return;
    if (nhol >= hcap) {
        hcap = hcap ? hcap * 2 : 64;
        hol = realloc(hol, (size_t)hcap * sizeof(long));
        if (!hol) exit(1);
    }
    hol[nhol++] = idx;
}

static void processLine(char **toks, int nt) {
    const char *cmd = toks[0];
    int na = nt - 1;
    const char *spec = NULL;
    int need = 0;

    if (strcmp(cmd, "valid") == 0) { spec = "V"; need = 1; }
    else if (strcmp(cmd, "weekday") == 0) { spec = "D"; need = 1; }
    else if (strcmp(cmd, "add") == 0) { spec = "DN"; need = 2; }
    else if (strcmp(cmd, "diff") == 0) { spec = "DD"; need = 2; }
    else if (strcmp(cmd, "addmonths") == 0) { spec = "DN"; need = 2; }
    else if (strcmp(cmd, "isoweek") == 0) { spec = "D"; need = 1; }
    else if (strcmp(cmd, "fromiso") == 0) { spec = "W"; need = 1; }
    else if (strcmp(cmd, "nth") == 0) { spec = "KSM"; need = 3; }
    else if (strcmp(cmd, "workdays") == 0) { spec = "DD"; need = 2; }
    else if (strcmp(cmd, "holiday") == 0) { spec = "D"; need = 1; }
    else {
        puts("ERROR bad query");
        return;
    }

    if (na != need || nt > MAXT) {
        puts("ERROR bad query");
        return;
    }

    if (strcmp(cmd, "valid") == 0) {
        long y, m, d;
        puts(parseDate(toks[1], &y, &m, &d) ? "YES" : "NO");
        return;
    }

    long v[3][3];
    memset(v, 0, sizeof(v));

    for (int i = 0; i < na; i++) {
        const char *t = toks[i + 1];
        switch (spec[i]) {
            case 'D':
                if (!parseDate(t, &v[i][0], &v[i][1], &v[i][2])) {
                    puts("ERROR invalid date");
                    return;
                }
                break;
            case 'W':
                if (!parseWeek(t, &v[i][0], &v[i][1], &v[i][2])) {
                    puts("ERROR invalid date");
                    return;
                }
                break;
            case 'M':
                if (!parseMonth(t, &v[i][0], &v[i][1])) {
                    puts("ERROR invalid date");
                    return;
                }
                break;
            case 'N':
                if (!parseNum(t, &v[i][0])) {
                    puts("ERROR bad number");
                    return;
                }
                break;
            case 'K':
                if (!parseCount(t, &v[i][0])) {
                    puts("ERROR bad number");
                    return;
                }
                break;
            case 'S': {
                long wd;
                if (!parseWD(t, &wd)) {
                    puts("ERROR bad weekday");
                    return;
                }
                v[i][0] = wd;
                break;
            }
            default:
                break;
        }
    }

    if (strcmp(cmd, "weekday") == 0) {
        long idx = dayIdx(v[0][0], v[0][1], v[0][2]);
        puts(full_names[idx % 7]);
    } else if (strcmp(cmd, "add") == 0) {
        long idx = dayIdx(v[0][0], v[0][1], v[0][2]);
        long r = idx + v[1][0];
        if (r < 0 || r > MAXI) {
            puts("ERROR out of range");
        } else {
            printDate(r);
        }
    } else if (strcmp(cmd, "diff") == 0) {
        long a = dayIdx(v[0][0], v[0][1], v[0][2]);
        long b = dayIdx(v[1][0], v[1][1], v[1][2]);
        printf("%ld\n", b - a);
    } else if (strcmp(cmd, "addmonths") == 0) {
        long y = v[0][0], m = v[0][1], d = v[0][2];
        long N = v[1][0];
        long total = y * 12 + (m - 1) + N;
        long q = total / 12;
        long r = total % 12;
        if (r < 0) { r += 12; q--; }
        long newy = q, newm = r + 1;
        if (newy < 1 || newy > 9999) {
            puts("ERROR out of range");
        } else {
            long L = mlen(newy, newm);
            long nd = d < L ? d : L;
            printf("%04ld-%02ld-%02ld\n", newy, newm, nd);
        }
    } else if (strcmp(cmd, "isoweek") == 0) {
        long idx = dayIdx(v[0][0], v[0][1], v[0][2]);
        long wd = idx % 7;
        long T = idx - wd + 3;
        long Y, M, D;
        civil(T, &Y, &M, &D);
        long t = T - yearStart(Y) + 1;
        long week = 1 + (t - 1) / 7;
        printf("%04ld-W%02ld-%ld\n", Y, week, wd + 1);
    } else if (strcmp(cmd, "fromiso") == 0) {
        long y = v[0][0], w = v[0][1], d = v[0][2];
        long jan1 = yearStart(y);
        long jan4 = jan1 + 3;
        long mon1 = jan4 - (jan4 % 7);
        long r = mon1 + (w - 1) * 7 + (d - 1);
        if (r < 0 || r > MAXI) {
            puts("ERROR out of range");
        } else {
            printDate(r);
        }
    } else if (strcmp(cmd, "nth") == 0) {
        long K = v[0][0];
        long wdT = v[1][0];
        long y = v[2][0], m = v[2][1];
        long f = dayIdx(y, m, 1);
        long L = mlen(y, m);
        if (K > 0) {
            long off = ((wdT - f % 7) % 7 + 7) % 7;
            long day = 1 + off + (K - 1) * 7;
            if (day > L) {
                puts("NONE");
            } else {
                printf("%04ld-%02ld-%02ld\n", y, m, day);
            }
        } else {
            long last = f + L - 1;
            long wl = last % 7;
            long off = ((wl - wdT) % 7 + 7) % 7;
            long lastOcc = L - off;
            long day = lastOcc - ((-K) - 1) * 7;
            if (day < 1) {
                puts("NONE");
            } else {
                printf("%04ld-%02ld-%02ld\n", y, m, day);
            }
        }
    } else if (strcmp(cmd, "workdays") == 0) {
        long a = dayIdx(v[0][0], v[0][1], v[0][2]);
        long b = dayIdx(v[1][0], v[1][1], v[1][2]);
        if (a > b) { long tmp = a; a = b; b = tmp; }
        long cnt = wdCountPrefix(b + 1) - wdCountPrefix(a);
        for (long i = 0; i < nhol; i++) {
            long h = hol[i];
            if (h >= a && h <= b && (h % 7) < 5) cnt--;
        }
        printf("%ld\n", cnt);
    } else if (strcmp(cmd, "holiday") == 0) {
        long idx = dayIdx(v[0][0], v[0][1], v[0][2]);
        addHoliday(idx);
        puts("OK");
    }
}

static char *readLine(void) {
    size_t cap = 128, len = 0;
    char *buf = malloc(cap);
    int c;
    if (!buf) exit(1);
    while ((c = getchar()) != EOF && c != '\n') {
        if (len + 1 >= cap) {
            cap *= 2;
            buf = realloc(buf, cap);
            if (!buf) exit(1);
        }
        buf[len++] = (char)c;
    }
    if (c == EOF && len == 0) {
        free(buf);
        return NULL;
    }
    buf[len] = 0;
    return buf;
}

int main(void) {
    MAXI = dayIdx(9999, 12, 31);
    char *line;
    while ((line = readLine()) != NULL) {
        char *toks[MAXT];
        int nt = 0;
        char *p = line;
        for (;;) {
            while (*p == ' ' || *p == '\t') p++;
            if (!*p) break;
            char *st = p;
            while (*p && *p != ' ' && *p != '\t') p++;
            if (*p) { *p = 0; p++; }
            if (nt < MAXT) toks[nt] = st;
            nt++;
        }
        if (nt > 0) processLine(toks, nt);
        free(line);
    }
    free(hol);
    return 0;
}
```