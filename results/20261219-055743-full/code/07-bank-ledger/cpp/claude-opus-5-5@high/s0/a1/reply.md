Approach:

- **Tokenizing.** Each line is split on spaces and tabs. A stray `\r` from Windows line endings is also treated as a separator. Names never contain whitespace, so this is safe. A line with no tokens is blank and prints nothing.
- **Exact money.** A valid amount is parsed into an integer number of cents.
  - It has at most 15 integer digits and 2 decimals, so the value is below 10^17 cents. That fits in a 64-bit integer.
  - Balances are guaranteed to stay below 10^15, so they fit as well, and no floating point is needed.
- **Validation order.** The checks follow the specified order:
  1. Command name and token count.
  2. Duplicate `OPEN`.
  3. Amount format and positivity.
  4. Account existence, checking `from` before `to`.
  5. Same account.
  6. Insufficient funds.
- **Output.** A `std::map` keeps accounts in byte order. Each balance is printed as `cents/100` followed by a two-digit remainder. All output is buffered into one string for speed.

```cpp
#include <bits/stdc++.h>
using namespace std;

static bool parseAmount(const string& s, long long& cents) {
    size_t i = 0, n = s.size();
    long long ip = 0;
    size_t d = 0;
    while (i < n && isdigit((unsigned char)s[i])) { ip = ip * 10 + (s[i] - '0'); i++; d++; }
    if (d < 1 || d > 15) return false;
    long long frac = 0;
    if (i < n) {
        if (s[i] != '.') return false;
        i++;
        size_t f = 0;
        while (i < n && isdigit((unsigned char)s[i])) { frac = frac * 10 + (s[i] - '0'); i++; f++; }
        if (f < 1 || f > 2 || i != n) return false;
        if (f == 1) frac *= 10;
    }
    cents = ip * 100 + frac;
    return cents > 0;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    map<string, long long> acc;
    string line, out;
    out.reserve(1 << 22);
    while (getline(cin, line)) {
        vector<string> t;
        string cur;
        for (char c : line) {
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '\v' || c == '\f') {
                if (!cur.empty()) { t.push_back(cur); cur.clear(); }
            } else cur += c;
        }
        if (!cur.empty()) t.push_back(cur);
        if (t.empty()) continue;
        const string& cmd = t[0];
        string res;
        if (cmd == "OPEN" && t.size() == 2) {
            if (acc.count(t[1])) res = "ERR account exists";
            else { acc[t[1]] = 0; res = "OK"; }
        } else if ((cmd == "DEPOSIT" || cmd == "WITHDRAW") && t.size() == 3) {
            long long a;
            if (!parseAmount(t[2], a)) res = "ERR invalid amount";
            else {
                auto it = acc.find(t[1]);
                if (it == acc.end()) res = "ERR no such account";
                else if (cmd == "DEPOSIT") { it->second += a; res = "OK"; }
                else {
                    if (a > it->second) res = "ERR insufficient funds";
                    else { it->second -= a; res = "OK"; }
                }
            }
        } else if (cmd == "TRANSFER" && t.size() == 4) {
            long long a;
            if (!parseAmount(t[3], a)) res = "ERR invalid amount";
            else {
                auto f = acc.find(t[1]);
                if (f == acc.end()) res = "ERR no such account";
                else {
                    auto g = acc.find(t[2]);
                    if (g == acc.end()) res = "ERR no such account";
                    else if (t[1] == t[2]) res = "ERR same account";
                    else if (a > f->second) res = "ERR insufficient funds";
                    else { f->second -= a; g->second += a; res = "OK"; }
                }
            }
        } else {
            res = "ERR bad command";
        }
        out += res;
        out += '\n';
    }
    out += "BALANCES\n";
    for (auto& [name, b] : acc) {
        out += name;
        out += ' ';
        out += to_string(b / 100);
        out += '.';
        long long r = b % 100;
        out += char('0' + r / 10);
        out += char('0' + r % 10);
        out += '\n';
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```