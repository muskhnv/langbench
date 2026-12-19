This is a schoolbook multiplication in base 10^9. With at most about 2,200 limbs per number, that is roughly 5 million limb operations, well within limits. The sign is negative only when the signs differ and the product is nonzero, and zero is printed without a sign.

```cpp
#include <bits/stdc++.h>
using namespace std;

static const unsigned long long BASE = 1000000000ULL;

vector<unsigned long long> parseDigits(const string& s) {
    vector<unsigned long long> limbs;
    int end = (int)s.size();
    for (int pos = end; pos > 0; pos -= 9) {
        int start = max(0, pos - 9);
        unsigned long long v = 0;
        for (int k = start; k < pos; ++k) {
            v = v * 10 + (s[k] - '0');
        }
        limbs.push_back(v);
    }
    while (limbs.size() > 1 && limbs.back() == 0) limbs.pop_back();
    if (limbs.empty()) limbs.push_back(0);
    return limbs;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    string a, b;
    cin >> a >> b;

    bool negA = false, negB = false;
    if (!a.empty() && a[0] == '-') { negA = true; a = a.substr(1); }
    if (!b.empty() && b[0] == '-') { negB = true; b = b.substr(1); }

    vector<unsigned long long> A = parseDigits(a);
    vector<unsigned long long> B = parseDigits(b);

    size_t n = A.size(), m = B.size();
    vector<unsigned long long> res(n + m + 1, 0);

    for (size_t i = 0; i < n; ++i) {
        unsigned long long carry = 0;
        unsigned long long ai = A[i];
        for (size_t j = 0; j < m; ++j) {
            unsigned long long cur = res[i + j] + ai * B[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        size_t k = i + m;
        while (carry) {
            unsigned long long cur = res[k] + carry;
            res[k] = cur % BASE;
            carry = cur / BASE;
            ++k;
        }
    }

    while (res.size() > 1 && res.back() == 0) res.pop_back();

    bool isZero = (res.size() == 1 && res[0] == 0);
    bool negative = (negA != negB) && !isZero;

    string out;
    if (negative) out.push_back('-');
    {
        string top = to_string(res.back());
        out += top;
        for (int i = (int)res.size() - 2; i >= 0; --i) {
            string part = to_string(res[i]);
            out += string(9 - part.size(), '0');
            out += part;
        }
    }
    cout << out << "\n";
    return 0;
}
```