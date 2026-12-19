#include <bits/stdc++.h>
using namespace std;
typedef unsigned long long ull;
static const ull B = 1000000000ULL;

vector<ull> parse(string s, bool &neg) {
    // strip whitespace
    string t;
    for (char c : s) if (!isspace((unsigned char)c)) t += c;
    neg = false;
    if (!t.empty() && t[0] == '-') { neg = true; t = t.substr(1); }
    if (!t.empty() && t[0] == '+') t = t.substr(1);
    if (t.empty()) t = "0";
    vector<ull> v;
    int n = t.size();
    for (int end = n; end > 0; end -= 9) {
        int st = max(0, end - 9);
        ull x = 0;
        for (int k = st; k < end; k++) x = x * 10 + (t[k] - '0');
        v.push_back(x);
    }
    return v;
}

int main() {
    string s1, s2;
    getline(cin, s1);
    getline(cin, s2);
    bool n1, n2;
    vector<ull> a = parse(s1, n1), b = parse(s2, n2);
    vector<ull> r(a.size() + b.size() + 1, 0);
    for (size_t i = 0; i < a.size(); i++) {
        ull carry = 0;
        ull ai = a[i];
        if (ai == 0) continue;
        for (size_t j = 0; j < b.size(); j++) {
            ull cur = r[i + j] + ai * b[j] + carry;
            carry = cur / B;
            r[i + j] = cur % B;
        }
        size_t k = i + b.size();
        while (carry) {
            ull cur = r[k] + carry;
            carry = cur / B;
            r[k] = cur % B;
            k++;
        }
    }
    while (r.size() > 1 && r.back() == 0) r.pop_back();
    bool zero = (r.size() == 1 && r[0] == 0);
    string out;
    if (!zero && (n1 != n2)) out += '-';
    out += to_string(r.back());
    char buf[16];
    for (int i = (int)r.size() - 2; i >= 0; i--) {
        snprintf(buf, sizeof(buf), "%09llu", r[i]);
        out += buf;
    }
    printf("%s\n", out.c_str());
    return 0;
}
