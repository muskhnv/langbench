```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static const int MLEN[12] = {31,28,31,30,31,30,31,31,30,31,30,31};
static const char* LNAMES[7] = {"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
static const char* SNAMES[7] = {"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};

ll daysBefore(ll y) {
    ll p = y - 1;
    return p * 365 + p / 4 - p / 100 + p / 400;
}
bool isLeap(ll y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }
int mlen(ll y, int m) {
    if (m == 2) return isLeap(y) ? 29 : 28;
    return MLEN[m - 1];
}
ll yearOf(ll n) {
    ll y = n * 400 / 146097 + 1;
    if (y < 1) y = 1;
    while (daysBefore(y + 1) <= n) y++;
    while (y > 1 && daysBefore(y) > n) y--;
    return y;
}
void toDate(ll n, ll& y, int& m, int& d) {
    y = yearOf(n);
    ll doy = n - daysBefore(y);
    m = 1;
    while (true) {
        int L = mlen(y, m);
        if (doy < L) break;
        doy -= L;
        m++;
    }
    d = (int)doy + 1;
}
ll fromDate(ll y, int m, int d) {
    ll s = daysBefore(y);
    for (int i = 1; i < m; i++) s += mlen(y, i);
    return s + d - 1;
}
ll NMAX;

string fmtDate(ll n) {
    ll y; int m, d;
    toDate(n, y, m, d);
    char buf[32];
    snprintf(buf, sizeof buf, "%04lld-%02d-%02d", y, m, d);
    return buf;
}
bool allDigits(const string& s, size_t from, size_t count) {
    for (size_t i = from; i < from + count; i++)
        if (!isdigit((unsigned char)s[i])) return false;
    return true;
}
int numAt(const string& s, size_t from, size_t len) {
    int v = 0;
    for (size_t i = from; i < from + len; i++) v = v * 10 + (s[i] - '0');
    return v;
}
bool parseDate(const string& t, ll& n) {
    if (t.size() != 10) return false;
    if (!allDigits(t, 0, 4) || t[4] != '-' || !allDigits(t, 5, 2) || t[7] != '-' || !allDigits(t, 8, 2)) return false;
    ll y = numAt(t, 0, 4);
    int m = numAt(t, 5, 2), d = numAt(t, 8, 2);
    if (y < 1 || m < 1 || m > 12) return false;
    if (d < 1 || d > mlen(y, m)) return false;
    n = fromDate(y, m, d);
    return true;
}
bool parseMonth(const string& t, ll& y, int& m) {
    if (t.size() != 7) return false;
    if (!allDigits(t, 0, 4) || t[4] != '-' || !allDigits(t, 5, 2)) return false;
    y = numAt(t, 0, 4);
    m = numAt(t, 5, 2);
    if (y < 1 || m < 1 || m > 12) return false;
    return true;
}
int isoWeeks(ll y) {
    int j = (int)(daysBefore(y) % 7);
    if (j == 3) return 53;
    if (isLeap(y) && j == 2) return 53;
    return 52;
}
ll isoStart(ll y) {
    ll jan4 = daysBefore(y) + 3;
    return jan4 - jan4 % 7;
}
bool parseIso(const string& t, ll& n) {
    if (t.size() != 10) return false;
    if (!allDigits(t, 0, 4) || t[4] != '-' || t[5] != 'W' || !allDigits(t, 6, 2) || t[8] != '-' || !isdigit((unsigned char)t[9])) return false;
    ll y = numAt(t, 0, 4);
    int w = numAt(t, 6, 2);
    int d = t[9] - '0';
    if (y < 1) return false;
    if (d < 1 || d > 7) return false;
    if (w < 1 || w > isoWeeks(y)) return false;
    n = isoStart(y) + 7LL * (w - 1) + (d - 1);
    return true;
}
bool parseNum(const string& t, ll& v) {
    size_t i = 0;
    bool neg = false;
    if (!t.empty() && t[0] == '-') { neg = true; i = 1; }
    if (t.size() < i) return false;
    size_t len = t.size() - i;
    if (len < 1 || len > 7) return false;
    if (!allDigits(t, i, len)) return false;
    v = 0;
    for (size_t j = i; j < t.size(); j++) v = v * 10 + (t[j] - '0');
    if (neg) v = -v;
    return true;
}
bool parseCount(const string& t, int& k) {
    static const char* opts[] = {"1","2","3","4","5","-1","-2","-3","-4","-5"};
    for (int i = 0; i < 10; i++) {
        if (t == opts[i]) { k = atoi(opts[i]); return true; }
    }
    return false;
}
bool parseWeekday(const string& t, int& idx) {
    for (int i = 0; i < 7; i++) if (t == SNAMES[i]) { idx = i; return true; }
    return false;
}

set<ll> hol;

string process(const vector<string>& t) {
    if (t.empty()) return "";
    const string& c = t[0];
    size_t na = t.size() - 1;
    int expected = -1;
    if (c == "valid" || c == "weekday" || c == "isoweek" || c == "fromiso" || c == "holiday") expected = 1;
    else if (c == "add" || c == "diff" || c == "addmonths" || c == "workdays") expected = 2;
    else if (c == "nth") expected = 3;
    if (expected < 0 || (int)na != expected) return "ERROR bad query";

    const string ERR_DATE = "ERROR invalid date";
    const string ERR_NUM = "ERROR bad number";
    const string ERR_RANGE = "ERROR out of range";

    if (c == "valid") {
        ll n;
        return parseDate(t[1], n) ? "YES" : "NO";
    }
    if (c == "weekday") {
        ll n;
        if (!parseDate(t[1], n)) return ERR_DATE;
        return LNAMES[n % 7];
    }
    if (c == "add") {
        ll n, N;
        if (!parseDate(t[1], n)) return ERR_DATE;
        if (!parseNum(t[2], N)) return ERR_NUM;
        ll r = n + N;
        if (r < 0 || r > NMAX) return ERR_RANGE;
        return fmtDate(r);
    }
    if (c == "diff") {
        ll a, b;
        if (!parseDate(t[1], a)) return ERR_DATE;
        if (!parseDate(t[2], b)) return ERR_DATE;
        return to_string(b - a);
    }
    if (c == "addmonths") {
        ll n, N;
        if (!parseDate(t[1], n)) return ERR_DATE;
        if (!parseNum(t[2], N)) return ERR_NUM;
        ll y; int m, d;
        toDate(n, y, m, d);
        ll total = y * 12 + (m - 1) + N;
        ll ny = total / 12;
        if (total % 12 < 0) ny--;
        ll nm = total - ny * 12 + 1;
        if (ny < 1 || ny > 9999) return ERR_RANGE;
        int day = min(d, mlen(ny, (int)nm));
        return fmtDate(fromDate(ny, (int)nm, day));
    }
    if (c == "isoweek") {
        ll n;
        if (!parseDate(t[1], n)) return ERR_DATE;
        ll wd = n % 7;
        ll T = n - wd + 3;
        ll Y = yearOf(T);
        ll week = 1 + (T - daysBefore(Y)) / 7;
        char buf[64];
        snprintf(buf, sizeof buf, "%04lld-W%02lld-%lld", Y, week, wd + 1);
        return buf;
    }
    if (c == "fromiso") {
        ll n;
        if (!parseIso(t[1], n)) return ERR_DATE;
        if (n > NMAX) return ERR_RANGE;
        return fmtDate(n);
    }
    if (c == "nth") {
        int k;
        if (!parseCount(t[1], k)) return ERR_NUM;
        int wi;
        if (!parseWeekday(t[2], wi)) return "ERROR bad weekday";
        ll y; int m;
        if (!parseMonth(t[3], y, m)) return ERR_DATE;
        vector<int> days;
        int L = mlen(y, m);
        for (int dd = 1; dd <= L; dd++) {
            ll s = fromDate(y, m, dd);
            if ((int)(s % 7) == wi) days.push_back(dd);
        }
        int sz = (int)days.size();
        int idx;
        if (k > 0) idx = k - 1;
        else idx = sz + k;
        if (idx < 0 || idx >= sz) return "NONE";
        return fmtDate(fromDate(y, m, days[idx]));
    }
    if (c == "workdays") {
        ll a, b;
        if (!parseDate(t[1], a)) return ERR_DATE;
        if (!parseDate(t[2], b)) return ERR_DATE;
        ll lo = min(a, b), hi = max(a, b);
        auto f = [](ll x) -> ll { return (x / 7) * 5 + min(x % 7, (ll)5); };
        ll cnt = f(hi + 1) - f(lo);
        for (ll h : hol) {
            if (h >= lo && h <= hi && h % 7 < 5) cnt--;
        }
        return to_string(cnt);
    }
    if (c == "holiday") {
        ll n;
        if (!parseDate(t[1], n)) return ERR_DATE;
        hol.insert(n);
        return "OK";
    }
    return "ERROR bad query";
}

int main() {
    NMAX = daysBefore(10000) - 1;
    string line;
    string out;
    while (getline(cin, line)) {
        vector<string> tokens;
        string cur;
        for (char ch : line) {
            if (ch == ' ' || ch == '\t') {
                if (!cur.empty()) { tokens.push_back(cur); cur.clear(); }
            } else {
                cur.push_back(ch);
            }
        }
        if (!cur.empty()) tokens.push_back(cur);
        if (tokens.empty()) continue;
        out += process(tokens);
        out += '\n';
    }
    cout << out;
    return 0;
}
```