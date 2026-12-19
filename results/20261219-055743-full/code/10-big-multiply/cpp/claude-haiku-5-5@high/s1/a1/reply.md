This is schoolbook multiplication in base 10^9. Each number is split into 9-digit limbs, and the limb products are accumulated with a per-row carry. At 20 000 digits that is about 2 200 × 2 200 ≈ 5 million limb multiplications, well within limits. The sign is negative only when the signs differ and the product is nonzero, so `-0` is never printed.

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
        for (int i = start; i < end; i++) {
            v = v * 10 + (unsigned long long)(s[i] - '0');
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

    vector<unsigned long long> A = toLimbs(a);
    vector<unsigned long long> B = toLimbs(b);

    bool aZero = (A.size() == 1 && A[0] == 0);
    bool bZero = (B.size() == 1 && B[0] == 0);

    if (aZero || bZero) {
        cout << "0" << "\n";
        return 0;
    }

    size_t na = A.size(), nb = B.size();
    vector<unsigned long long> R(na + nb, 0);

    for (size_t i = 0; i < na; i++) {
        unsigned long long carry = 0;
        for (size_t j = 0; j < nb; j++) {
            unsigned long long cur = R[i + j] + A[i] * B[j] + carry;
            R[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        size_t k = i + nb;
        while (carry > 0) {
            unsigned long long cur = R[k] + carry;
            R[k] = cur % BASE;
            carry = cur / BASE;
            k++;
        }
    }

    while (R.size() > 1 && R.back() == 0) R.pop_back();

    bool neg = (negA != negB);

    string out;
    out.reserve(R.size() * 9 + 2);
    if (neg) out.push_back('-');
    {
        char buf[32];
        snprintf(buf, sizeof(buf), "%llu", R.back());
        out += buf;
    }
    for (int i = (int)R.size() - 2; i >= 0; i--) {
        char buf[16];
        snprintf(buf, sizeof(buf), "%09llu", R[i]);
        out += buf;
    }
    out.push_back('\n');
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```