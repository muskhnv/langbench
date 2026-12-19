```cpp
#include <bits/stdc++.h>
using namespace std;

// Parses an amount matching ^[0-9]{1,15}(\.[0-9]{1,2})?$ and > 0, into cents.
static bool parseAmount(const string& s, long long& cents) {
    size_t i = 0, n = s.size();
    size_t d1 = 0;
    long long ip = 0;
    while (i < n && isdigit(static_cast<unsigned char>(s[i]))) {
        ip = ip * 10 + (s[i] - '0');
        ++i;
        ++d1;
    }
    if (d1 < 1 || d1 > 15) return false;
    long long fp = 0;
    size_t d2 = 0;
    if (i < n && s[i] == '.') {
        ++i;
        while (i < n && isdigit(static_cast<unsigned char>(s[i]))) {
            fp = fp * 10 + (s[i] - '0');
            ++i;
            ++d2;
        }
        if (d2 < 1 || d2 > 2) return false;
        if (d2 == 1) fp *= 10;
    }
    if (i != n) return false;
    cents = ip * 100 + fp;
    return cents > 0;
}

static string formatCents(long long c) {
    long long ip = c / 100;
    long long fp = c % 100;
    string r = to_string(ip);
    r += '.';
    if (fp < 10) r += '0';
    r += to_string(fp);
    return r;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    map<string, long long> acc;
    string out;
    string line;

    while (getline(cin, line)) {
        // tokenize on space, tab, carriage return
        vector<string> tok;
        {
            string cur;
            for (char ch : line) {
                if (ch == ' ' || ch == '\t' || ch == '\r') {
                    if (!cur.empty()) {
                        tok.push_back(cur);
                        cur.clear();
                    }
                } else {
                    cur += ch;
                }
            }
            if (!cur.empty()) tok.push_back(cur);
        }
        if (tok.empty()) continue;

        const string& cmd = tok[0];
        if (cmd == "OPEN") {
            if (tok.size() != 2) { out += "ERR bad command\n"; continue; }
            const string& name = tok[1];
            if (acc.count(name)) { out += "ERR account exists\n"; continue; }
            acc[name] = 0;
            out += "OK\n";
        } else if (cmd == "DEPOSIT" || cmd == "WITHDRAW") {
            if (tok.size() != 3) { out += "ERR bad command\n"; continue; }
            const string& name = tok[1];
            long long amt;
            if (!parseAmount(tok[2], amt)) { out += "ERR invalid amount\n"; continue; }
            auto it = acc.find(name);
            if (it == acc.end()) { out += "ERR no such account\n"; continue; }
            if (cmd == "DEPOSIT") {
                it->second += amt;
                out += "OK\n";
            } else {
                if (amt > it->second) { out += "ERR insufficient funds\n"; continue; }
                it->second -= amt;
                out += "OK\n";
            }
        } else if (cmd == "TRANSFER") {
            if (tok.size() != 4) { out += "ERR bad command\n"; continue; }
            const string& from = tok[1];
            const string& to = tok[2];
            long long amt;
            if (!parseAmount(tok[3], amt)) { out += "ERR invalid amount\n"; continue; }
            auto fi = acc.find(from);
            if (fi == acc.end()) { out += "ERR no such account\n"; continue; }
            auto ti = acc.find(to);
            if (ti == acc.end()) { out += "ERR no such account\n"; continue; }
            if (from == to) { out += "ERR same account\n"; continue; }
            if (amt > fi->second) { out += "ERR insufficient funds\n"; continue; }
            fi->second -= amt;
            ti->second += amt;
            out += "OK\n";
        } else {
            out += "ERR bad command\n";
        }
    }

    out += "BALANCES\n";
    for (const auto& kv : acc) {
        out += kv.first;
        out += ' ';
        out += formatCents(kv.second);
        out += '\n';
    }
    cout << out;
    return 0;
}
```