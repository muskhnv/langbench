This is a single-pass parser: it reads all of stdin, splits records and fields with quote handling (`""` becomes `"`, and quoted fields may contain commas and newlines), then computes per-column stats. Integers are checked with the `^-?[0-9]+$` rule, and `stoll` handles leading zeros and `-0` correctly. I haven't compiled or run it.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    string s((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t p = 0, n = s.size();
    vector<vector<string>> recs;

    while (p < n) {
        vector<string> rec;
        while (true) {
            string f;
            if (p < n && s[p] == '"') {
                p++;
                while (p < n) {
                    if (s[p] == '"') {
                        if (p + 1 < n && s[p + 1] == '"') {
                            f += '"';
                            p += 2;
                        } else {
                            p++;
                            break;
                        }
                    } else {
                        f += s[p];
                        p++;
                    }
                }
                // skip any unexpected characters until separator (defensive)
                while (p < n && s[p] != ',' && s[p] != '\n') p++;
            } else {
                while (p < n && s[p] != ',' && s[p] != '\n') f += s[p++];
            }
            rec.push_back(std::move(f));
            if (p < n && s[p] == ',') {
                p++;
                continue;
            }
            if (p < n && s[p] == '\n') p++;
            break;
        }
        recs.push_back(std::move(rec));
    }

    if (recs.empty()) return 0;

    const vector<string>& header = recs[0];
    size_t cols = header.size();

    auto isInt = [](const string& v) -> bool {
        size_t i = 0;
        if (i < v.size() && v[i] == '-') i++;
        if (i >= v.size()) return false;
        for (; i < v.size(); i++) {
            if (v[i] < '0' || v[i] > '9') return false;
        }
        return true;
    };

    for (size_t j = 0; j < cols; j++) {
        long long cnt = 0;
        bool allInt = true;
        long long mn = 0, mx = 0, sum = 0;
        size_t maxlen = 0;
        bool first = true;

        for (size_t r = 1; r < recs.size(); r++) {
            if (j >= recs[r].size()) continue;
            const string& v = recs[r][j];
            if (v.empty()) continue;
            cnt++;
            maxlen = max(maxlen, v.size());
            if (allInt) {
                if (isInt(v)) {
                    long long x = stoll(v);
                    if (first) {
                        mn = mx = x;
                        first = false;
                    } else {
                        mn = min(mn, x);
                        mx = max(mx, x);
                    }
                    sum += x;
                } else {
                    allInt = false;
                }
            }
        }

        const string& h = header[j];
        if (cnt == 0) {
            cout << h << ": empty\n";
        } else if (allInt) {
            cout << h << ": int count=" << cnt << " min=" << mn
                 << " max=" << mx << " sum=" << sum << "\n";
        } else {
            cout << h << ": text count=" << cnt << " maxlen=" << maxlen << "\n";
        }
    }

    return 0;
}
```