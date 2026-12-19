The approach: sort the intervals by left endpoint, then sweep once, extending the current merged interval whenever the next one starts at or before its right end (so touching intervals like `[1,3)` and `[3,5)` merge). The union length is at most 2·10^18, which fits in a signed 64-bit integer.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    long long n;
    if (!(cin >> n)) {
        cout << 0 << "\n" << 0 << "\n";
        return 0;
    }

    vector<pair<long long, long long>> v;
    v.reserve(n);
    for (long long i = 0; i < n; ++i) {
        long long l, r;
        cin >> l >> r;
        v.emplace_back(l, r);
    }

    sort(v.begin(), v.end());

    vector<pair<long long, long long>> res;
    for (const auto& p : v) {
        if (!res.empty() && p.first <= res.back().second) {
            res.back().second = max(res.back().second, p.second);
        } else {
            res.push_back(p);
        }
    }

    long long total = 0;
    for (const auto& p : res) {
        total += p.second - p.first;
    }

    cout << res.size() << "\n";
    for (const auto& p : res) {
        cout << p.first << " " << p.second << "\n";
    }
    cout << total << "\n";
    return 0;
}
```