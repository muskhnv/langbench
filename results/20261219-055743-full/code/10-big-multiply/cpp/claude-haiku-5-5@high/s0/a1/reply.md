The approach is schoolbook multiplication in base 10^9. Each number is split into 9-digit limbs, and the product is accumulated row by row with per-row carry propagation, so intermediate sums stay well within 64 bits. With at most about 2,223 limbs per operand, this is roughly 5 million multiply-adds, which is fast. The sign is negative only when exactly one input is negative and the product is nonzero. Leading zeros are stripped, and a zero result prints as `0`.

```cpp
#include <bits/stdc++.h>
using namespace std;

static const unsigned long long BASE = 1000000000ULL;

vector<unsigned long long> toLimbs(const string& s) {
    vector<unsigned long long> limbs;
    int n = (int)s.size();
    for (int end = n; end > 0; end -= 9) {
        int start = max(0, end - 9);
        unsigned long long v = 0;
        for (int k = start; k < end; ++k) v = v * 10 + (s[k] - '0');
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

    vector<unsigned long long> A = toLimbs(a);
    vector<unsigned long long> B = toLimbs(b);
    size_t na = A.size(), nb = B.size();

    vector<unsigned long long> R(na + nb, 0);
    for (size_t i = 0; i < na; ++i) {
        unsigned long long carry = 0;
        unsigned long long ai = A[i];
        for (size_t j = 0; j < nb; ++j) {
            unsigned long long cur = R[i + j] + ai * B[j] + carry;
            R[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        R[i + nb] = carry;
    }

    while (R.size() > 1 && R.back() == 0) R.pop_back();

    bool isZero = (R.size() == 1 && R[0] == 0);
    bool neg = (negA != negB) && !isZero;

    string out;
    if (neg) out.push_back('-');
    // most significant limb
    out += to_string(R.back());
    for (int i = (int)R.size() - 2; i >= 0; --i) {
        char buf[16];
        snprintf(buf, sizeof(buf), "%09llu", R[i]);
        out += buf;
    }
    cout << out << "\n";
    return 0;
}
```