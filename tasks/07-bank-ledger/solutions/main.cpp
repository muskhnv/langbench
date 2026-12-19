#include <algorithm>
#include <cctype>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <queue>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;

static bool parseAmount(const string& s, long long& cents) {
    size_t i = 0, n = s.size();
    size_t intDigits = 0;
    long long ip = 0;
    while (i < n && s[i] >= '0' && s[i] <= '9') { ip = ip * 10 + (s[i] - '0'); ++i; ++intDigits; }
    if (intDigits < 1 || intDigits > 15) return false;
    long long frac = 0;
    if (i < n) {
        if (s[i] != '.') return false;
        ++i;
        size_t fd = 0;
        while (i < n && s[i] >= '0' && s[i] <= '9') { frac = frac * 10 + (s[i] - '0'); ++i; ++fd; }
        if (fd < 1 || fd > 2 || i != n) return false;
        if (fd == 1) frac *= 10;
    }
    cents = ip * 100 + frac;
    return cents > 0;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    unordered_map<string, long long> bal;
    bal.reserve(1 << 18);
    string line, out;
    out.reserve(1 << 22);
    vector<string> tok;
    while (getline(cin, line)) {
        tok.clear();
        size_t i = 0, n = line.size();
        while (i < n) {
            while (i < n && isspace((unsigned char)line[i])) ++i;
            if (i >= n) break;
            size_t j = i;
            while (j < n && !isspace((unsigned char)line[j])) ++j;
            tok.emplace_back(line, i, j - i);
            i = j;
        }
        if (tok.empty()) continue;
        const string& c = tok[0];
        size_t need = 0;
        if (c == "OPEN") need = 2;
        else if (c == "DEPOSIT" || c == "WITHDRAW") need = 3;
        else if (c == "TRANSFER") need = 4;
        if (need == 0 || tok.size() != need) { out += "ERR bad command\n"; continue; }
        if (c == "OPEN") {
            if (bal.count(tok[1])) { out += "ERR account exists\n"; continue; }
            bal.emplace(tok[1], 0);
            out += "OK\n";
            continue;
        }
        long long amt;
        if (!parseAmount(tok[need - 1], amt)) { out += "ERR invalid amount\n"; continue; }
        if (c == "DEPOSIT" || c == "WITHDRAW") {
            auto it = bal.find(tok[1]);
            if (it == bal.end()) { out += "ERR no such account\n"; continue; }
            if (c == "DEPOSIT") { it->second += amt; out += "OK\n"; continue; }
            if (amt > it->second) { out += "ERR insufficient funds\n"; continue; }
            it->second -= amt; out += "OK\n"; continue;
        }
        auto f = bal.find(tok[1]);
        if (f == bal.end()) { out += "ERR no such account\n"; continue; }
        auto t = bal.find(tok[2]);
        if (t == bal.end()) { out += "ERR no such account\n"; continue; }
        if (tok[1] == tok[2]) { out += "ERR same account\n"; continue; }
        if (amt > f->second) { out += "ERR insufficient funds\n"; continue; }
        f->second -= amt; t->second += amt; out += "OK\n";
    }
    out += "BALANCES\n";
    vector<pair<string, long long>> v(bal.begin(), bal.end());
    sort(v.begin(), v.end());
    char buf[64];
    for (auto& [name, b] : v) {
        snprintf(buf, sizeof buf, " %lld.%02lld\n", b / 100, b % 100);
        out += name; out += buf;
    }
    fwrite(out.data(), 1, out.size(), stdout);
}
