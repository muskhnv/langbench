```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static const int MLEN[13] = {0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
static const char* WD_SHORT[7] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
static const char* WD_LONG[7] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};

bool leapY(ll y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }

int mlen(ll y, int m) {
    if (m == 2) return leapY(y) ? 29 : 28;
    return MLEN[m];
}

// days since 0001-01-01 (day 0 = Monday); requires y >= 1
ll daysFrom(ll y, int m, int d) {
    ll y1 = y - 1;
    ll r = 365 * y1 + y1 / 4 - y1 / 100 + y1 / 400;
    for (int i = 1; i < m; i++) r += mlen(y, i);
    r += d - 1;
    return r;
}

ll yearStart(ll y) { return daysFrom(y, 1, 1); }

ll yearOf(ll n) {
    ll lo = 1, hi = 10000;
    while (lo < hi) {
        ll mid = (lo + hi + 1) / 2;
        if (yearStart(mid) <= n) lo = mid;
        else hi = mid - 1;
    }
    return lo;
}

void toDate(ll n, ll& y, int& m, int& d) {
    y = yearOf(n);
    ll rem = n - yearStart(y);
    m = 1;
    while (rem >= mlen(y, m)) {
        rem -= mlen(y, m);
        m++;
    }
    d = (int)rem + 1;
}

const ll MAXD = daysFrom(9999, 12, 31);

ll wdIdx(ll n) { return ((n % 7) + 7) % 7; }

void printDate(ll n) {
    ll y;
    int m, d;
    toDate(n, y, m, d);
    printf("%04lld-%02d-%02d\n", y, m, d);
}

bool isDig(char c) { return c >= '0' && c <= '9'; }

bool allDig(const string& s, int a, int b) {
    for (int i = a; i < b; i++)
        if (!isDig(s[i])) return false;
    return true;
}

int numAt(const string& s, int a, int b) {
    int v = 0;
    for (int i = a; i < b; i++) v = v * 10 + (s[i] - '0');
    return v;
}

int weeksIn(ll y) {
    ll jw = wdIdx(yearStart(y));
    if (jw == 3 || (leapY(y) && jw == 2)) return 53;
    return 52;
}

// date YYYY-MM-DD
bool parseDate(const string& s, ll& n) {
    if (s.size() != 10 || s[4] != '-' || s[7] != '-') return false;
    if (!allDig(s, 0, 4) || !allDig(s, 5, 7) || !allDig(s, 8, 10)) return false;
    ll y = numAt(s, 0, 4);
    int m = numAt(s, 5, 7), d = numAt(s, 8, 10);
    if (y < 1 || m < 1 || m > 12) return false;
    if (d < 1 || d > mlen(y, m)) return false;
    n = daysFrom(y, m, d);
    return true;
}

// month YYYY-MM
bool parseMonth(const string& s, ll& y, int& m) {
    if (s.size() != 7 || s[4] != '-') return false;
    if (!allDig(s, 0, 4) || !allDig(s, 5, 7)) return false;
    y = numAt(s, 0, 4);
    m = numAt(s, 5, 7);
    if (y < 1 || m < 1 || m > 12) return false;
    return true;
}

// ISO week YYYY-Www-d ; outputs day number
bool parseWeek(const string& s, ll& n) {
    if (s.size() != 10 || s[4] != '-' || s[5] != 'W' || s[8] != '-') return false;
    if (!allDig(s, 0, 4) || !allDig(s, 6, 8) || !isDig(s[9])) return false;
    ll y = numAt(s, 0, 4);
    int wk = numAt(s, 6, 8);
    int dw = s[9] - '0';
    if (y < 1) return false;
    if (dw < 1 || dw > 7) return false;
    if (wk < 1 || wk > weeksIn(y)) return false;
    ll jan4 = daysFrom(y, 1, 4);
    ll mon1 = jan4 - wdIdx(jan4);
    n = mon1 + (ll)(wk - 1) * 7 + (dw - 1);
    return true;
}

bool parseNum(const string& s, ll& v) {
    size_t i = 0;
    bool neg = false;
    if (!s.empty() && s[0] == '-') {
        neg = true;
        i = 1;
    }
    size_t len = s.size() - i;
    if (len < 1 || len > 7) return false;
    for (size_t j = i; j < s.size(); j++)
        if (!isDig(s[j])) return false;
    ll x = 0;
    for (size_t j = i; j < s.size(); j++) x = x * 10 + (s[j] - '0');
    v = neg ? -x : x;
    return true;
}

bool parseCount(const string& s, int& k) {
    static const char* opts[10] = {"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"};
    static const int vals[10] = {1, 2, 3, 4, 5, -1, -2, -3, -4, -5};
    for (int i = 0; i < 10; i++) {
        if (s == opts[i]) {
            k = vals[i];
            return true;
        }
    }
    return false;
}

int parseWeekday(const string& s) {
    for (int i = 0; i < 7; i++)
        if (s == WD_SHORT[i]) return i;
    return -1;
}

ll cntWeekdays(ll x) {
    // number of n in [0, x) with n%7 < 5
    return (x / 7) * 5 + min<ll>(x % 7, 5);
}

int main() {
    set<ll> hol;
    string line;
    while (getline(cin, line)) {
        vector<string> tok;
        string cur;
        for (char c : line) {
            if (c == ' ' || c == '\t') {
                if (!cur.empty()) {
                    tok.push_back(cur);
                    cur.clear();
                }
            } else {
                cur += c;
            }
        }
        if (!cur.empty()) tok.push_back(cur);
        if (tok.empty()) continue;

        const string& cmd = tok[0];
        size_t na = tok.size() - 1;
        auto bad = []() { puts("ERROR bad query"); };
        auto badDate = []() { puts("ERROR invalid date"); };
        auto badNum = []() { puts("ERROR bad number"); };
        auto outRange = []() { puts("ERROR out of range"); };

        if (cmd == "valid") {
            if (na != 1) { bad(); continue; }
            ll n;
            puts(parseDate(tok[1], n) ? "YES" : "NO");
        } else if (cmd == "weekday") {
            if (na != 1) { bad(); continue; }
            ll n;
            if (!parseDate(tok[1], n)) { badDate(); continue; }
            puts(WD_LONG[wdIdx(n)]);
        } else if (cmd == "add") {
            if (na != 2) { bad(); continue; }
            ll n, N;
            if (!parseDate(tok[1], n)) { badDate(); continue; }
            if (!parseNum(tok[2], N)) { badNum(); continue; }
            ll r = n + N;
            if (r < 0 || r > MAXD) { outRange(); continue; }
            printDate(r);
        } else if (cmd == "diff") {
            if (na != 2) { bad(); continue; }
            ll n1, n2;
            if (!parseDate(tok[1], n1)) { badDate(); continue; }
            if (!parseDate(tok[2], n2)) { badDate(); continue; }
            printf("%lld\n", n2 - n1);
        } else if (cmd == "addmonths") {
            if (na != 2) { bad(); continue; }
            ll n, N;
            if (!parseDate(tok[1], n)) { badDate(); continue; }
            if (!parseNum(tok[2], N)) { badNum(); continue; }
            ll y;
            int m, d;
            toDate(n, y, m, d);
            ll tot = y * 12 + (m - 1) + N;
            ll ty;
            if (tot >= 0) ty = tot / 12;
            else ty = -((-tot + 11) / 12);
            ll tm = tot - ty * 12 + 1;
            if (ty < 1 || ty > 9999) { outRange(); continue; }
            int dd = min<int>(d, mlen(ty, (int)tm));
            printDate(daysFrom(ty, (int)tm, dd));
        } else if (cmd == "isoweek") {
            if (na != 1) { bad(); continue; }
            ll n;
            if (!parseDate(tok[1], n)) { badDate(); continue; }
            ll wdi = wdIdx(n);
            ll T = n - wdi + 3;
            ll Y = yearOf(T);
            ll t = T - yearStart(Y) + 1;
            ll wk = 1 + (t - 1) / 7;
            printf("%04lld-W%02lld-%lld\n", Y, wk, wdi + 1);
        } else if (cmd == "fromiso") {
            if (na != 1) { bad(); continue; }
            ll n;
            if (!parseWeek(tok[1], n)) { badDate(); continue; }
            if (n < 0 || n > MAXD) { outRange(); continue; }
            printDate(n);
        } else if (cmd == "nth") {
            if (na != 3) { bad(); continue; }
            int K;
            if (!parseCount(tok[1], K)) { badNum(); continue; }
            int T = parseWeekday(tok[2]);
            if (T < 0) { puts("ERROR bad weekday"); continue; }
            ll y;
            int m;
            if (!parseMonth(tok[3], y, m)) { badDate(); continue; }
            int ml = mlen(y, m);
            ll first = daysFrom(y, m, 1);
            ll lastN = daysFrom(y, m, ml);
            int day = -1;
            if (K > 0) {
                ll off = ((T - wdIdx(first)) % 7 + 7) % 7;
                ll dd = 1 + off + 7LL * (K - 1);
                if (dd <= ml) day = (int)dd;
            } else {
                ll back = ((wdIdx(lastN) - T) % 7 + 7) % 7;
                ll lastDay = ml - back;
                ll dd = lastDay - 7LL * (-K - 1);
                if (dd >= 1) day = (int)dd;
            }
            if (day < 0) {
                puts("NONE");
            } else {
                printf("%04lld-%02d-%02d\n", y, m, day);
            }
        } else if (cmd == "workdays") {
            if (na != 2) { bad(); continue; }
            ll n1, n2;
            if (!parseDate(tok[1], n1)) { badDate(); continue; }
            if (!parseDate(tok[2], n2)) { badDate(); continue; }
            ll a = min(n1, n2), b = max(n1, n2);
            ll cnt = cntWeekdays(b + 1) - cntWeekdays(a);
            for (auto it = hol.lower_bound(a); it != hol.end() && *it <= b; ++it) {
                if (*it % 7 < 5) cnt--;
            }
            printf("%lld\n", cnt);
        } else if (cmd == "holiday") {
            if (na != 1) { bad(); continue; }
            ll n;
            if (!parseDate(tok[1], n)) { badDate(); continue; }
            hol.insert(n);
            puts("OK");
        } else {
            bad();
        }
    }
    return 0;
}
```