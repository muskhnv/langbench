Approach:

- **Tokenizing.** Each line is split on spaces and tabs. A trailing `\r` is also treated as whitespace so Windows line endings are harmless. A line with no tokens is blank and prints nothing.
- **Money as integers.** Amounts are stored as integer cents in a 64-bit integer, so no floating point is used. The largest valid amount has 15 integer digits plus 2 decimals, which is below 10^17 cents and fits easily. Balances are guaranteed to stay below 10^15, so they fit too.
- **Amount validation.** An amount has 1–15 digits, optionally followed by `.` and 1–2 digits. It must be greater than zero. A single decimal digit is scaled, so `.5` after a number means 50 cents.
- **Check order.** The checks run in the required order:
  1. Unknown command or wrong token count (`OPEN` needs 2 tokens, `DEPOSIT`/`WITHDRAW` 3, `TRANSFER` 4).
  2. `OPEN` of an existing account.
  3. Invalid amount.
  4. Missing account (`from` before `to`).
  5. Transfer to the same account.
  6. Insufficient funds.
- **Final listing.** Accounts are kept in a `std::map<std::string, long long>`, which iterates in byte order. Each balance is printed as whole units, a `.`, and the cents zero-padded to two digits.

```cpp
#include <bits/stdc++.h>
using namespace std;

static bool parseAmount(const string& s, long long& out) {
    size_t i = 0, n = s.size();
    long long ip = 0;
    size_t d = 0;
    while (i < n && isdigit((unsigned char)s[i])) { ip = ip * 10 + (s[i] - '0'); i++; d++; }
    if (d < 1 || d > 15) return false;
    long long fp = 0;
    if (i < n) {
        if (s[i] != '.') return false;
        i++;
        size_t fd = 0;
        while (i < n && isdigit((unsigned char)s[i])) { fp = fp * 10 + (s[i] - '0'); i++; fd++; }
        if (fd < 1 || fd > 2 || i != n) return false;
        if (fd == 1) fp *= 10;
    }
    out = ip * 100 + fp;
    return out > 0;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    map<string, long long> acc;
    string line, outbuf;
    vector<string> t;
    while (getline(cin, line)) {
        t.clear();
        size_t i = 0, n = line.size();
        while (i < n) {
            while (i < n && (line[i] == ' ' || line[i] == '\t' || line[i] == '\r')) i++;
            if (i >= n) break;
            size_t j = i;
            while (j < n && !(line[j] == ' ' || line[j] == '\t' || line[j] == '\r')) j++;
            t.emplace_back(line.substr(i, j - i));
            i = j;
        }
        if (t.empty()) continue;
        const string& c = t[0];
        string res;
        if (c == "OPEN") {
            if (t.size() != 2) res = "ERR bad command";
            else if (acc.count(t[1])) res = "ERR account exists";
            else { acc[t[1]] = 0; res = "OK"; }
        } else if (c == "DEPOSIT" || c == "WITHDRAW") {
            long long a;
            if (t.size() != 3) res = "ERR bad command";
            else if (!parseAmount(t[2], a)) res = "ERR invalid amount";
            else {
                auto it = acc.find(t[1]);
                if (it == acc.end()) res = "ERR no such account";
                else if (c == "DEPOSIT") { it->second += a; res = "OK"; }
                else if (it->second < a) res = "ERR insufficient funds";
                else { it->second -= a; res = "OK"; }
            }
        } else if (c == "TRANSFER") {
            long long a;
            if (t.size() != 4) res = "ERR bad command";
            else if (!parseAmount(t[3], a)) res = "ERR invalid amount";
            else {
                auto f = acc.find(t[1]);
                if (f == acc.end()) res = "ERR no such account";
                else {
                    auto g = acc.find(t[2]);
                    if (g == acc.end()) res = "ERR no such account";
                    else if (t[1] == t[2]) res = "ERR same account";
                    else if (f->second < a) res = "ERR insufficient funds";
                    else { f->second -= a; g->second += a; res = "OK"; }
                }
            }
        } else res = "ERR bad command";
        outbuf += res;
        outbuf += '\n';
    }
    outbuf += "BALANCES\n";
    for (auto& [k, v] : acc) {
        outbuf += k;
        outbuf += ' ';
        outbuf += to_string(v / 100);
        outbuf += '.';
        long long r = v % 100;
        outbuf += char('0' + r / 10);
        outbuf += char('0' + r % 10);
        outbuf += '\n';
    }
    fwrite(outbuf.data(), 1, outbuf.size(), stdout);
    return 0;
}
```