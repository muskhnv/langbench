## Approach

- **Parsing:** Each line is split on spaces, tabs, and carriage returns. Blank lines are skipped.
- **Command validation:** The command name is case-sensitive, and the token count must match it (`OPEN` 2, `DEPOSIT`/`WITHDRAW` 3, `TRANSFER` 4). Anything else prints `ERR bad command`.
- **Amounts:** Amounts are parsed by hand, following the regex literally: 1 to 15 integer digits, and an optional dot followed by 1 or 2 digits. The value is stored as integer cents, which avoids floating point. Zero is rejected.
- **Check order:** The checks run in the order given in the spec. For `TRANSFER`, the amount is validated before either account is looked up, then `<from>` is checked before `<to>`, then the same-account check runs, and the funds check comes last.
- **Storage:** Accounts live in a `std::map<string, long long>`, so iteration gives byte-order names. Balances are kept in cents, and the final output prints them as `whole.cents` with two decimals.

I haven't compiled or run this; the logic was checked by hand against the sample.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

// Parse amount string into cents. Returns false if invalid.
static bool parseAmount(const string& s, ll& cents) {
    size_t dot = s.find('.');
    string ip, fp;
    if (dot == string::npos) {
        ip = s;
    } else {
        ip = s.substr(0, dot);
        fp = s.substr(dot + 1);
        if (fp.size() < 1 || fp.size() > 2) return false;
        for (char c : fp) if (c < '0' || c > '9') return false;
    }
    if (ip.empty() || ip.size() > 15) return false;
    for (char c : ip) if (c < '0' || c > '9') return false;
    ll v = 0;
    for (char c : ip) v = v * 10 + (c - '0');
    ll f = 0;
    if (!fp.empty()) {
        if (fp.size() == 1) f = (fp[0] - '0') * 10;
        else f = (fp[0] - '0') * 10 + (fp[1] - '0');
    }
    cents = v * 100 + f;
    return cents > 0;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    map<string, ll> acc;
    string out;
    out.reserve(1 << 20);

    string line;
    while (getline(cin, line)) {
        vector<string> tok;
        string cur;
        for (char c : line) {
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                if (!cur.empty()) { tok.push_back(cur); cur.clear(); }
            } else {
                cur.push_back(c);
            }
        }
        if (!cur.empty()) tok.push_back(cur);
        if (tok.empty()) continue;

        const string& cmd = tok[0];
        size_t n = tok.size();
        const char* res = nullptr;

        if (cmd == "OPEN") {
            if (n != 2) res = "ERR bad command";
            else if (acc.count(tok[1])) res = "ERR account exists";
            else {
                acc[tok[1]] = 0;
                res = "OK";
            }
        } else if (cmd == "DEPOSIT") {
            if (n != 3) res = "ERR bad command";
            else {
                ll amt;
                if (!parseAmount(tok[2], amt)) res = "ERR invalid amount";
                else {
                    auto it = acc.find(tok[1]);
                    if (it == acc.end()) res = "ERR no such account";
                    else {
                        it->second += amt;
                        res = "OK";
                    }
                }
            }
        } else if (cmd == "WITHDRAW") {
            if (n != 3) res = "ERR bad command";
            else {
                ll amt;
                if (!parseAmount(tok[2], amt)) res = "ERR invalid amount";
                else {
                    auto it = acc.find(tok[1]);
                    if (it == acc.end()) res = "ERR no such account";
                    else if (it->second < amt) res = "ERR insufficient funds";
                    else {
                        it->second -= amt;
                        res = "OK";
                    }
                }
            }
        } else if (cmd == "TRANSFER") {
            if (n != 4) res = "ERR bad command";
            else {
                ll amt;
                if (!parseAmount(tok[3], amt)) res = "ERR invalid amount";
                else {
                    auto itf = acc.find(tok[1]);
                    if (itf == acc.end()) res = "ERR no such account";
                    else {
                        auto itt = acc.find(tok[2]);
                        if (itt == acc.end()) res = "ERR no such account";
                        else if (tok[1] == tok[2]) res = "ERR same account";
                        else if (itf->second < amt) res = "ERR insufficient funds";
                        else {
                            itf->second -= amt;
                            itt->second += amt;
                            res = "OK";
                        }
                    }
                }
            }
        } else {
            res = "ERR bad command";
        }

        out += res;
        out += '\n';
    }

    out += "BALANCES\n";
    for (const auto& kv : acc) {
        ll whole = kv.second / 100;
        ll frac = kv.second % 100;
        out += kv.first;
        out += ' ';
        out += to_string(whole);
        out += '.';
        if (frac < 10) out += '0';
        out += to_string(frac);
        out += '\n';
    }

    cout << out;
    return 0;
}
```