```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef long long ll;

#define MAXORD 3652058LL

static const int mdays[12] = {31,28,31,30,31,30,31,31,30,31,30,31};
static const char *wdnames[7] = {"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
static const char *wdtok[7] = {"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};

static unsigned char hol[MAXORD + 1];
static ll holList[8192];
static int holCount = 0;

static int isleap(ll y) { return (y % 4 == 0 && y % 100 != 0) || (y % 400 == 0); }

static int dim(ll y, int m) {
    if (m == 2 && isleap(y)) return 29;
    return mdays[m - 1];
}

static ll dbefore(ll y) {
    ll p = y - 1;
    return p * 365 + p / 4 - p / 100 + p / 400;
}

static ll ymd_to_ord(ll y, int m, int d) {
    ll o = dbefore(y);
    for (int i = 1; i < m; i++) o += dim(y, i);
    return o + d - 1;
}

static void ord_to_ymd(ll o, ll *y, int *m, int *d) {
    ll yy = (ll)((double)o / 365.2425) + 1;
    if (yy < 1) yy = 1;
    if (yy > 9999) yy = 9999;
    while (yy < 9999 && dbefore(yy + 1) <= o) yy++;
    while (yy > 1 && dbefore(yy) > o) yy--;
    ll doy = o - dbefore(yy);
    int mm = 1;
    while (doy >= dim(yy, mm)) {
        doy -= dim(yy, mm);
        mm++;
    }
    *y = yy;
    *m = mm;
    *d = (int)doy + 1;
}

static void print_date(ll o) {
    ll y; int m, d;
    ord_to_ymd(o, &y, &m, &d);
    printf("%04lld-%02d-%02d\n", y, m, d);
}

static int isdig(char c) { return c >= '0' && c <= '9'; }

static int digits(const char *s, int n) {
    for (int i = 0; i < n; i++) if (!isdig(s[i])) return 0;
    return 1;
}

static ll numv(const char *s, int n) {
    ll v = 0;
    for (int i = 0; i < n; i++) v = v * 10 + (s[i] - '0');
    return v;
}

static int parse_date(const char *s, ll *o) {
    if (strlen(s) != 10) return 0;
    if (s[4] != '-' || s[7] != '-') return 0;
    if (!digits(s, 4) || !digits(s + 5, 2) || !digits(s + 8, 2)) return 0;
    ll y = numv(s, 4);
    ll m = numv(s + 5, 2);
    ll d = numv(s + 8, 2);
    if (y < 1 || y > 9999) return 0;
    if (m < 1 || m > 12) return 0;
    if (d < 1 || d > dim(y, (int)m)) return 0;
    *o = ymd_to_ord(y, (int)m, (int)d);
    return 1;
}

static int parse_month(const char *s, ll *y, int *m) {
    if (strlen(s) != 7) return 0;
    if (s[4] != '-') return 0;
    if (!digits(s, 4) || !digits(s + 5, 2)) return 0;
    ll yy = numv(s, 4);
    ll mm = numv(s + 5, 2);
    if (yy < 1 || yy > 9999) return 0;
    if (mm < 1 || mm > 12) return 0;
    *y = yy;
    *m = (int)mm;
    return 1;
}

static int numweeks(ll y) {
    ll jan1 = ymd_to_ord(y, 1, 1);
    int wd = (int)(jan1 % 7);
    if (wd == 3) return 53;
    if (isleap(y) && wd == 2) return 53;
    return 52;
}

static ll iso_to_ord(ll y, ll w, ll d) {
    ll jan4 = ymd_to_ord(y, 1, 4);
    ll wd4 = jan4 % 7;
    ll mon1 = jan4 - wd4;
    return mon1 + 7 * (w - 1) + (d - 1);
}

static int parse_isoweek(const char *s, ll *o) {
    if (strlen(s) != 10) return 0;
    if (s[4] != '-' || s[5] != 'W' || s[8] != '-') return 0;
    if (!digits(s, 4) || !digits(s + 6, 2) || !digits(s + 9, 1)) return 0;
    ll y = numv(s, 4);
    ll w = numv(s + 6, 2);
    ll d = numv(s + 9, 1);
    if (y < 1 || y > 9999) return 0;
    if (w < 1 || w > numweeks(y)) return 0;
    if (d < 1 || d > 7) return 0;
    *o = iso_to_ord(y, w, d);
    return 1;
}

static int parse_num(const char *s, ll *v) {
    const char *p = s;
    int neg = 0;
    if (*p == '-') { neg = 1; p++; }
    int n = 0;
    ll val = 0;
    while (*p) {
        if (!isdig(*p)) return 0;
        val = val * 10 + (*p - '0');
        p++;
        n++;
    }
    if (n < 1 || n > 7) return 0;
    *v = neg ? -val : val;
    return 1;
}

static ll fcount(ll n) {
    /* number of weekdays (Mon..Fri) among ordinals [0, n) */
    return (n / 7) * 5 + (n % 7 < 5 ? n % 7 : 5);
}

static int isoweek_of(ll o, ll *Y, ll *w, int *wdp) {
    int wd = (int)(o % 7);
    ll T = o - wd + 3;
    ll y; int m, d;
    ord_to_ymd(T, &y, &m, &d);
    ll doy = T - dbefore(y);
    *Y = y;
    *w = 1 + doy / 7;
    *wdp = wd + 1;
    return 1;
}

int main(void) {
    static char line[8192];
    while (fgets(line, sizeof line, stdin)) {
        char *tok[64];
        int nt = 0;
        char *p = line;
        while (1) {
            while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') p++;
            if (!*p) break;
            if (nt < 64) tok[nt] = p;
            nt++;
            while (*p && !(*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r')) p++;
            if (*p) { *p = '\0'; p++; }
        }
        if (nt == 0) continue;

        const char *c = tok[0];
        int need;
        if (!strcmp(c, "valid")) need = 1;
        else if (!strcmp(c, "weekday")) need = 1;
        else if (!strcmp(c, "add")) need = 2;
        else if (!strcmp(c, "diff")) need = 2;
        else if (!strcmp(c, "addmonths")) need = 2;
        else if (!strcmp(c, "isoweek")) need = 1;
        else if (!strcmp(c, "fromiso")) need = 1;
        else if (!strcmp(c, "nth")) need = 3;
        else if (!strcmp(c, "workdays")) need = 2;
        else if (!strcmp(c, "holiday")) need = 1;
        else need = -1;

        if (need < 0 || nt - 1 != need) {
            puts("ERROR bad query");
            continue;
        }

        ll o1, o2, n;
        if (!strcmp(c, "valid")) {
            puts(parse_date(tok[1], &o1) ? "YES" : "NO");
        } else if (!strcmp(c, "weekday")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            puts(wdnames[o1 % 7]);
        } else if (!strcmp(c, "add")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            if (!parse_num(tok[2], &n)) { puts("ERROR bad number"); continue; }
            ll r = o1 + n;
            if (r < 0 || r > MAXORD) { puts("ERROR out of range"); continue; }
            print_date(r);
        } else if (!strcmp(c, "diff")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            if (!parse_date(tok[2], &o2)) { puts("ERROR invalid date"); continue; }
            printf("%lld\n", o2 - o1);
        } else if (!strcmp(c, "addmonths")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            if (!parse_num(tok[2], &n)) { puts("ERROR bad number"); continue; }
            ll y; int m, d;
            ord_to_ymd(o1, &y, &m, &d);
            ll total = y * 12 + (m - 1) + n;
            ll ny = total / 12;
            ll nm = total % 12;
            if (nm < 0) { nm += 12; ny--; }
            if (ny < 1 || ny > 9999) { puts("ERROR out of range"); continue; }
            int nmon = (int)nm + 1;
            int nd = d;
            int dm = dim(ny, nmon);
            if (nd > dm) nd = dm;
            print_date(ymd_to_ord(ny, nmon, nd));
        } else if (!strcmp(c, "isoweek")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            ll Y, w; int wdv;
            isoweek_of(o1, &Y, &w, &wdv);
            printf("%04lld-W%02lld-%d\n", Y, w, wdv);
        } else if (!strcmp(c, "fromiso")) {
            if (!parse_isoweek(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            if (o1 < 0 || o1 > MAXORD) { puts("ERROR out of range"); continue; }
            print_date(o1);
        } else if (!strcmp(c, "nth")) {
            ll k;
            static const char *kt[10] = {"1","2","3","4","5","-1","-2","-3","-4","-5"};
            static const int kv[10] = {1,2,3,4,5,-1,-2,-3,-4,-5};
            int kidx = -1;
            for (int i = 0; i < 10; i++) if (!strcmp(tok[1], kt[i])) { kidx = i; break; }
            if (kidx < 0) { puts("ERROR bad number"); continue; }
            k = kv[kidx];
            int wdi = -1;
            for (int i = 0; i < 7; i++) if (!strcmp(tok[2], wdtok[i])) { wdi = i; break; }
            if (wdi < 0) { puts("ERROR bad weekday"); continue; }
            ll my; int mm;
            if (!parse_month(tok[3], &my, &mm)) { puts("ERROR invalid date"); continue; }
            ll first = ymd_to_ord(my, mm, 1);
            int wd0 = (int)(first % 7);
            int dmon = dim(my, mm);
            if (k > 0) {
                int off = (wdi - wd0 + 7) % 7;
                ll day = 1 + off + 7 * (k - 1);
                if (day > dmon) puts("NONE");
                else printf("%04lld-%02d-%02lld\n", my, mm, day);
            } else {
                int wdl = (int)((first + dmon - 1) % 7);
                int off = (wdl - wdi + 7) % 7;
                ll cand = dmon - off;
                cand -= 7 * (-k - 1);
                if (cand < 1) puts("NONE");
                else printf("%04lld-%02d-%02lld\n", my, mm, cand);
            }
        } else if (!strcmp(c, "workdays")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            if (!parse_date(tok[2], &o2)) { puts("ERROR invalid date"); continue; }
            ll lo = o1 < o2 ? o1 : o2;
            ll hi = o1 < o2 ? o2 : o1;
            ll cnt = fcount(hi + 1) - fcount(lo);
            for (int i = 0; i < holCount; i++) {
                ll h = holList[i];
                if (h >= lo && h <= hi && (h % 7) <= 4) cnt--;
            }
            printf("%lld\n", cnt);
        } else if (!strcmp(c, "holiday")) {
            if (!parse_date(tok[1], &o1)) { puts("ERROR invalid date"); continue; }
            if (!hol[o1]) {
                hol[o1] = 1;
                if (holCount < 8192) holList[holCount++] = o1;
            }
            puts("OK");
        }
    }
    return 0;
}
```