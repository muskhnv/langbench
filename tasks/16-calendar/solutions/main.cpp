#include <cstdio>
#include <iostream>
#include <set>
#include <string>
#include <vector>

using namespace std;
typedef long long ll;

static bool isLeap(ll y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }
static int monthLen(ll y, int m) {
    static const int L[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    return (m == 2 && isLeap(y)) ? 29 : L[m - 1];
}
// days from 0001-01-01 to Jan 1 of year y (y >= 1)
static ll daysBeforeYear(ll y) {
    ll p = y - 1;
    return 365 * p + p / 4 - p / 100 + p / 400;
}
static ll dayOfYear0(ll y, int m, int d) { // 0-based
    ll r = 0;
    for (int i = 1; i < m; i++) r += monthLen(y, i);
    return r + d - 1;
}
static ll toDays(ll y, int m, int d) { return daysBeforeYear(y) + dayOfYear0(y, m, d); }

static const ll MAXDAY = 3652058; // toDays(9999,12,31)

static void fromDays(ll n, ll &y, int &m, int &d) {
    y = n * 400 / 146097 + 1;
    while (y > 1 && daysBeforeYear(y) > n) y--;
    while (daysBeforeYear(y + 1) <= n) y++;
    ll r = n - daysBeforeYear(y);
    m = 1;
    while (r >= monthLen(y, m)) { r -= monthLen(y, m); m++; }
    d = (int)r + 1;
}
static int wdOf(ll n) { return (int)(((n % 7) + 7) % 7); } // 0 = Monday

static string fmtDate(ll n) {
    ll y; int m, d;
    fromDays(n, y, m, d);
    char buf[32];
    snprintf(buf, sizeof buf, "%04lld-%02d-%02d", y, m, d);
    return buf;
}

static bool dig(char c) { return c >= '0' && c <= '9'; }

static bool parseDate(const string &s, ll &out) {
    if (s.size() != 10) return false;
    for (int i : {0, 1, 2, 3, 5, 6, 8, 9}) if (!dig(s[i])) return false;
    if (s[4] != '-' || s[7] != '-') return false;
    int y = stoi(s.substr(0, 4)), m = stoi(s.substr(5, 2)), d = stoi(s.substr(8, 2));
    if (y < 1 || m < 1 || m > 12 || d < 1 || d > monthLen(y, m)) return false;
    out = toDays(y, m, d);
    return true;
}
static bool parseMonth(const string &s, int &y, int &m) {
    if (s.size() != 7) return false;
    for (int i : {0, 1, 2, 3, 5, 6}) if (!dig(s[i])) return false;
    if (s[4] != '-') return false;
    y = stoi(s.substr(0, 4)); m = stoi(s.substr(5, 2));
    return y >= 1 && m >= 1 && m <= 12;
}
static int isoWeeks(ll y) {
    int w = wdOf(daysBeforeYear(y)); // weekday of Jan 1
    if (w == 3 || (isLeap(y) && w == 2)) return 53;
    return 52;
}
static bool parseIso(const string &s, ll &out) {
    if (s.size() != 10) return false;
    for (int i : {0, 1, 2, 3, 6, 7, 9}) if (!dig(s[i])) return false;
    if (s[4] != '-' || s[5] != 'W' || s[8] != '-') return false;
    int y = stoi(s.substr(0, 4)), w = stoi(s.substr(6, 2)), d = s[9] - '0';
    if (y < 1 || d < 1 || d > 7 || w < 1 || w > isoWeeks(y)) return false;
    ll jan4 = daysBeforeYear(y) + 3;
    ll mon1 = jan4 - wdOf(jan4);
    out = mon1 + (ll)(w - 1) * 7 + (d - 1);
    return true;
}
static bool parseNum(const string &s, ll &out) {
    size_t i = 0;
    bool neg = false;
    if (!s.empty() && s[0] == '-') { neg = true; i = 1; }
    size_t nd = s.size() - i;
    if (nd < 1 || nd > 7) return false;
    ll v = 0;
    for (; i < s.size(); i++) { if (!dig(s[i])) return false; v = v * 10 + (s[i] - '0'); }
    out = neg ? -v : v;
    return true;
}
static bool parseCount(const string &s, int &out) {
    static const char *ok[] = {"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"};
    for (const char *o : ok) if (s == o) { out = stoi(s); return true; }
    return false;
}
static bool parseWd(const string &s, int &out) {
    static const char *n[] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"};
    for (int i = 0; i < 7; i++) if (s == n[i]) { out = i; return true; }
    return false;
}

static ll workdaysBefore(ll n) { // workdays in [0, n), n >= 0
    return (n / 7) * 5 + min<ll>(n % 7, 5);
}

static set<ll> holidays;

static const string E_Q = "ERROR bad query", E_D = "ERROR invalid date", E_N = "ERROR bad number",
                    E_W = "ERROR bad weekday", E_R = "ERROR out of range";

static string process(const vector<string> &t) {
    const string &c = t[0];
    size_t na = t.size() - 1;
    auto argc = [&](size_t k) { return na == k; };
    if (c == "valid") {
        if (!argc(1)) return E_Q;
        ll x;
        return parseDate(t[1], x) ? "YES" : "NO";
    }
    if (c == "weekday") {
        if (!argc(1)) return E_Q;
        ll x;
        if (!parseDate(t[1], x)) return E_D;
        static const char *names[] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
        return names[wdOf(x)];
    }
    if (c == "add") {
        if (!argc(2)) return E_Q;
        ll x, n;
        if (!parseDate(t[1], x)) return E_D;
        if (!parseNum(t[2], n)) return E_N;
        ll r = x + n;
        if (r < 0 || r > MAXDAY) return E_R;
        return fmtDate(r);
    }
    if (c == "diff") {
        if (!argc(2)) return E_Q;
        ll a, b;
        if (!parseDate(t[1], a)) return E_D;
        if (!parseDate(t[2], b)) return E_D;
        return to_string(b - a);
    }
    if (c == "addmonths") {
        if (!argc(2)) return E_Q;
        ll x, n;
        if (!parseDate(t[1], x)) return E_D;
        if (!parseNum(t[2], n)) return E_N;
        ll y; int m, d;
        fromDays(x, y, m, d);
        ll idx = y * 12 + (m - 1) + n;
        ll ny = idx >= 0 ? idx / 12 : -((-idx + 11) / 12);
        int nm = (int)(idx - ny * 12) + 1;
        if (ny < 1 || ny > 9999) return E_R;
        int nd = min(d, monthLen(ny, nm));
        return fmtDate(toDays(ny, nm, nd));
    }
    if (c == "isoweek") {
        if (!argc(1)) return E_Q;
        ll x;
        if (!parseDate(t[1], x)) return E_D;
        int wd = wdOf(x);
        ll T = x - wd + 3;
        ll ty; int tm, td;
        fromDays(T, ty, tm, td);
        ll tdoy = T - daysBeforeYear(ty) + 1;
        ll wk = 1 + (tdoy - 1) / 7;
        char buf[32];
        snprintf(buf, sizeof buf, "%04lld-W%02lld-%d", ty, wk, wd + 1);
        return buf;
    }
    if (c == "fromiso") {
        if (!argc(1)) return E_Q;
        ll x;
        if (!parseIso(t[1], x)) return E_D;
        if (x < 0 || x > MAXDAY) return E_R;
        return fmtDate(x);
    }
    if (c == "nth") {
        if (!argc(3)) return E_Q;
        int k, wd, y, m;
        if (!parseCount(t[1], k)) return E_N;
        if (!parseWd(t[2], wd)) return E_W;
        if (!parseMonth(t[3], y, m)) return E_D;
        ll first = toDays(y, m, 1);
        int len = monthLen(y, m);
        ll last = first + len - 1;
        if (k > 0) {
            ll f = first + ((wd - wdOf(first)) % 7 + 7) % 7;
            ll r = f + (ll)(k - 1) * 7;
            if (r > last) return "NONE";
            return fmtDate(r);
        } else {
            ll l = last - ((wdOf(last) - wd) % 7 + 7) % 7;
            ll r = l - (ll)(-k - 1) * 7;
            if (r < first) return "NONE";
            return fmtDate(r);
        }
    }
    if (c == "workdays") {
        if (!argc(2)) return E_Q;
        ll a, b;
        if (!parseDate(t[1], a)) return E_D;
        if (!parseDate(t[2], b)) return E_D;
        if (a > b) swap(a, b);
        ll cnt = workdaysBefore(b + 1) - workdaysBefore(a);
        for (auto it = holidays.lower_bound(a); it != holidays.end() && *it <= b; ++it)
            if (wdOf(*it) < 5) cnt--;
        return to_string(cnt);
    }
    if (c == "holiday") {
        if (!argc(1)) return E_Q;
        ll x;
        if (!parseDate(t[1], x)) return E_D;
        holidays.insert(x);
        return "OK";
    }
    return E_Q;
}

int main() {
    ios::sync_with_stdio(false);
    string line, out;
    while (getline(cin, line)) {
        vector<string> t;
        string cur;
        for (char ch : line) {
            if (ch == ' ' || ch == '\t') {
                if (!cur.empty()) { t.push_back(cur); cur.clear(); }
            } else cur += ch;
        }
        if (!cur.empty()) t.push_back(cur);
        if (t.empty()) continue;
        out += process(t);
        out += '\n';
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
