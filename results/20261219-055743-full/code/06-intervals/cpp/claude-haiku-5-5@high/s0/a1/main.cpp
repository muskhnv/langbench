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
