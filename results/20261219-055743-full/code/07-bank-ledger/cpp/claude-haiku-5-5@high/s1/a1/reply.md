```cpp
#include <bits/stdc++.h>
using namespace std;

// Parses an amount token into integer cents.
// Returns true if valid (matches ^[0-9]{1,15}(\.[0-9]{1,2})?$ and > 0).
static bool parseAmount(const string& s, long long& cents) {
    size_t dot = s.find('.');
    string ip, fp;
    if (dot == string::npos) {
        ip = s;
        fp = "";
    } else {
        ip = s.substr(0, dot);
        fp = s.substr(dot + 1);
        if (fp.empty() || fp.size() > 2) return false;
        for (char c : fp) if (c < '0' || c > '9') return false;
    }
    if (ip.empty() || ip.size() > 15) return false;
    for (char c : ip) if (c < '0' || c > '9') return false;
    long long iv = 0;
    for (char c : ip) iv = iv * 10 + (c - '0');
    long long fv = 0;
    if (fp.size() == 1) fv = (fp[0] - '0') * 10;
    else if (fp.size() == 2) fv = (fp[0] - '0') * 10 + (fp[1] - '0');
    cents = iv * 100 + fv;
    return cents > 0;
}

static string formatCents(long long c) {
    long long whole = c / 100;
    long long frac = c % 100;
    string r = to_string(whole);
    r += '.';
    if (frac < 10) r += '0';
    r += to_string(frac);
    return r;
}

static void tokenize(const string& line, vector<string>& out) {
    out.clear();
    size_t i = 0, n = line.size();
    while (i < n) {
        while (i < n && (line[i] == ' ' || line[i] == '\t' || line[i] == '\r' || line[i] == '\v' || line[i] == '\f')) ++i;
        if (i >= n) break;
        size_t j = i;
        while (j < n && !(line[j] == ' ' || line[j] == '\t' || line[j] == '\r' || line[j] == '\v' || line[j] == '\f')) ++j;
        out.push_back(line.substr(i, j - i));
        i = j;
    }
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    map<string, long long> acc;  // name -> balance in cents
    string out;
    out.reserve(1 << 20);

    string line;
    vector<string> tok;
    while (getline(cin, line)) {
        tokenize(line, tok);
        if (tok.empty()) continue;
        const string& cmd = tok[0];
        size_t n = tok.size();

        if (cmd == "OPEN" && n == 2) {
            const string& name = tok[1];
            if (acc.count(name)) {
                out += "ERR account exists\n";
            } else {
                acc[name] = 0;
                out += "OK\n";
            }
        } else if (cmd == "DEPOSIT" && n == 3) {
            long long amt;
            if (!parseAmount(tok[2], amt)) {
                out += "ERR invalid amount\n";
                continue;
            }
            auto it = acc.find(tok[1]);
            if (it == acc.end()) {
                out += "ERR no such account\n";
                continue;
            }
            it->second += amt;
            out += "OK\n";
        } else if (cmd == "WITHDRAW" && n == 3) {
            long long amt;
            if (!parseAmount(tok[2], amt)) {
                out += "ERR invalid amount\n";
                continue;
            }
            auto it = acc.find(tok[1]);
            if (it == acc.end()) {
                out += "ERR no such account\n";
                continue;
            }
            if (it->second < amt) {
                out += "ERR insufficient funds\n";
                continue;
            }
            it->second -= amt;
            out += "OK\n";
        } else if (cmd == "TRANSFER" && n == 4) {
            long long amt;
            if (!parseAmount(tok[3], amt)) {
                out += "ERR invalid amount\n";
                continue;
            }
            auto itF = acc.find(tok[1]);
            if (itF == acc.end()) {
                out += "ERR no such account\n";
                continue;
            }
            auto itT = acc.find(tok[2]);
            if (itT == acc.end()) {
                out += "ERR no such account\n";
                continue;
            }
            if (tok[1] == tok[2]) {
                out += "ERR same account\n";
                continue;
            }
            if (itF->second < amt) {
                out += "ERR insufficient funds\n";
                continue;
            }
            itF->second -= amt;
            itT->second += amt;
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
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```