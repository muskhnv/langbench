#include <bits/stdc++.h>
using namespace std;

static bool parseAmount(const string& s, long long& cents) {
    size_t n = s.size(), i = 0;
    long long ip = 0;
    while (i < n && isdigit((unsigned char)s[i])) { ip = ip * 10 + (s[i] - '0'); i++; if (i > 15) return false; }
    if (i == 0 || i > 15) return false;
    long long fp = 0;
    if (i < n) {
        if (s[i] != '.') return false;
        i++;
        size_t st = i;
        while (i < n && isdigit((unsigned char)s[i])) { i++; }
        size_t len = i - st;
        if (i != n) return false;
        if (len < 1 || len > 2) return false;
        if (len == 1) fp = (s[st] - '0') * 10;
        else fp = (s[st] - '0') * 10 + (s[st + 1] - '0');
    }
    cents = ip * 100 + fp;
    return cents > 0;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    map<string, long long> acc;
    string line, out;
    vector<string> t;
    while (getline(cin, line)) {
        t.clear();
        size_t i = 0, n = line.size();
        while (i < n) {
            while (i < n && (line[i] == ' ' || line[i] == '\t' || line[i] == '\r')) i++;
            if (i >= n) break;
            size_t st = i;
            while (i < n && !(line[i] == ' ' || line[i] == '\t' || line[i] == '\r')) i++;
            t.push_back(line.substr(st, i - st));
        }
        if (t.empty()) continue;
        const string& c = t[0];
        if (c == "OPEN" && t.size() == 2) {
            if (acc.count(t[1])) out += "ERR account exists\n";
            else { acc[t[1]] = 0; out += "OK\n"; }
        } else if ((c == "DEPOSIT" || c == "WITHDRAW") && t.size() == 3) {
            long long a;
            if (!parseAmount(t[2], a)) { out += "ERR invalid amount\n"; continue; }
            auto it = acc.find(t[1]);
            if (it == acc.end()) { out += "ERR no such account\n"; continue; }
            if (c == "DEPOSIT") { it->second += a; out += "OK\n"; }
            else {
                if (a > it->second) out += "ERR insufficient funds\n";
                else { it->second -= a; out += "OK\n"; }
            }
        } else if (c == "TRANSFER" && t.size() == 4) {
            long long a;
            if (!parseAmount(t[3], a)) { out += "ERR invalid amount\n"; continue; }
            auto f = acc.find(t[1]);
            if (f == acc.end()) { out += "ERR no such account\n"; continue; }
            auto g = acc.find(t[2]);
            if (g == acc.end()) { out += "ERR no such account\n"; continue; }
            if (t[1] == t[2]) { out += "ERR same account\n"; continue; }
            if (a > f->second) { out += "ERR insufficient funds\n"; continue; }
            f->second -= a; g->second += a;
            out += "OK\n";
        } else {
            out += "ERR bad command\n";
        }
    }
    out += "BALANCES\n";
    for (auto& [k, v] : acc) {
        out += k;
        out += ' ';
        out += to_string(v / 100);
        out += '.';
        long long r = v % 100;
        out += char('0' + r / 10);
        out += char('0' + r % 10);
        out += '\n';
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
