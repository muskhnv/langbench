The approach is schoolbook multiplication on base-10⁹ limbs, which is fast enough at this input size.

1. **Parsing.** Strip an optional leading `-`. Split the digit string into 9-digit limbs, least significant limb first. A 20 000-digit number becomes about 2 223 limbs.
2. **Multiplication.** Use the O(n·m) method, propagating the carry inside each row, so every intermediate value fits in `uint64_t`:
   - `res[i+j] + a[i]*b[j] + carry < 10⁹ + 10¹⁸ + 10¹⁸ < 1.8·10¹⁹`.
   - The full product takes about 5 million limb multiplications, which is trivial.
3. **Output.**
   - Trim leading zero limbs.
   - Print the top limb without padding and every other limb zero-padded to 9 digits.
   - Print `-` only if the signs differ and the result is nonzero, so `-0` never appears.

```cpp
#include <bits/stdc++.h>
using namespace std;

static const uint64_t BASE = 1000000000ULL;

vector<uint64_t> parse(const string& s) {
    vector<uint64_t> r;
    int n = s.size();
    for (int end = n; end > 0; end -= 9) {
        int st = max(0, end - 9);
        uint64_t v = 0;
        for (int k = st; k < end; k++) v = v * 10 + (s[k] - '0');
        r.push_back(v);
    }
    return r;
}

int main() {
    string x, y;
    cin >> x >> y;
    bool nx = false, ny = false;
    if (!x.empty() && x[0] == '-') { nx = true; x = x.substr(1); }
    if (!y.empty() && y[0] == '-') { ny = true; y = y.substr(1); }
    vector<uint64_t> a = parse(x), b = parse(y);
    vector<uint64_t> res(a.size() + b.size() + 1, 0);
    for (size_t i = 0; i < a.size(); i++) {
        if (a[i] == 0) continue;
        uint64_t carry = 0;
        uint64_t ai = a[i];
        size_t j = 0;
        for (; j < b.size(); j++) {
            uint64_t cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        size_t k = i + j;
        while (carry) {
            uint64_t cur = res[k] + carry;
            res[k] = cur % BASE;
            carry = cur / BASE;
            k++;
        }
    }
    while (res.size() > 1 && res.back() == 0) res.pop_back();
    bool zero = (res.size() == 1 && res[0] == 0);
    string out;
    if (!zero && (nx != ny)) out += '-';
    out += to_string(res.back());
    char buf[16];
    for (int i = (int)res.size() - 2; i >= 0; i--) {
        snprintf(buf, sizeof(buf), "%09llu", (unsigned long long)res[i]);
        out += buf;
    }
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```