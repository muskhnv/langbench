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
static const uint64_t BASE = 10000000ULL; // 1e7
static const int W = 7;

static vector<uint64_t> toLimbs(const string& d) {
    vector<uint64_t> r;
    for (int end = (int)d.size(); end > 0; end -= W) {
        int start = max(0, end - W);
        uint64_t x = 0;
        for (int i = start; i < end; ++i) x = x * 10 + (d[i] - '0');
        r.push_back(x);
    }
    return r;
}

int main() {
    string a, b;
    cin >> a >> b;
    bool na = false, nb = false;
    if (!a.empty() && a[0] == '-') { na = true; a.erase(0, 1); }
    if (!b.empty() && b[0] == '-') { nb = true; b.erase(0, 1); }
    vector<uint64_t> x = toLimbs(a), y = toLimbs(b);
    vector<uint64_t> r(x.size() + y.size() + 1, 0);
    for (size_t i = 0; i < x.size(); ++i) {
        uint64_t xi = x[i];
        if (!xi) continue;
        uint64_t* rp = r.data() + i;
        for (size_t j = 0; j < y.size(); ++j) rp[j] += xi * y[j];
    }
    uint64_t carry = 0;
    for (size_t i = 0; i < r.size(); ++i) {
        uint64_t v = r[i] + carry;
        r[i] = v % BASE;
        carry = v / BASE;
    }
    while (carry) { r.push_back(carry % BASE); carry /= BASE; }
    while (r.size() > 1 && r.back() == 0) r.pop_back();
    bool zero = (r.size() == 1 && r[0] == 0);
    string out;
    if (!zero && (na != nb)) out += '-';
    out += to_string(r.back());
    char buf[16];
    for (int i = (int)r.size() - 2; i >= 0; --i) {
        snprintf(buf, sizeof buf, "%07llu", (unsigned long long)r[i]);
        out += buf;
    }
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
}
