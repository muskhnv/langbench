This reads `K`, then scans the rest of the input byte by byte, collecting maximal runs of ASCII letters and lowercasing them. Counts go into a hash map, then the entries are sorted by count descending and word ascending, and the top `K` are printed. Input is about 4 MB, so this runs comfortably in time.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    long long K;
    if (!(cin >> K)) {
        return 0;
    }

    unordered_map<string, long long> cnt;
    cnt.reserve(1 << 16);

    string cur;
    cur.reserve(64);
    istreambuf_iterator<char> it(cin), end;
    for (; it != end; ++it) {
        unsigned char c = static_cast<unsigned char>(*it);
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) {
            if (c >= 'A' && c <= 'Z') c = c - 'A' + 'a';
            cur.push_back(static_cast<char>(c));
        } else {
            if (!cur.empty()) {
                cnt[cur]++;
                cur.clear();
            }
        }
    }
    if (!cur.empty()) {
        cnt[cur]++;
        cur.clear();
    }

    vector<pair<string, long long>> v(cnt.begin(), cnt.end());
    sort(v.begin(), v.end(), [](const pair<string, long long>& a, const pair<string, long long>& b) {
        if (a.second != b.second) return a.second > b.second;
        return a.first < b.first;
    });

    string out;
    long long lim = min<long long>(K, (long long)v.size());
    for (long long i = 0; i < lim; ++i) {
        out += v[i].first;
        out += ' ';
        out += to_string(v[i].second);
        out += '\n';
    }
    cout << out;
    return 0;
}
```