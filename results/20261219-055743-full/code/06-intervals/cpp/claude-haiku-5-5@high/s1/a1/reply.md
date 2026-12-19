The approach is to sort the intervals by left endpoint, then sweep through them, extending the current merged interval whenever the next one starts at or before its right end (so touching intervals like `[1,3)` and `[3,5)` merge). The union length is at most 2·10^18, which fits in a 64-bit signed integer.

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

    vector<pair<long long, long long>> merged;
    for (auto &p : v) {
        if (!merged.empty() && p.first <= merged.back().second) {
            if (p.second > merged.back().second) {
                merged.back().second = p.second;
            }
        } else {
            merged.push_back(p);
        }
    }

    long long total = 0;
    for (auto &p : merged) {
        total += p.second - p.first;
    }

    cout << merged.size() << "\n";
    for (auto &p : merged) {
        cout << p.first << " " << p.second << "\n";
    }
    cout << total << "\n";
    return 0;
}
```