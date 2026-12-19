This parser reads all of stdin and walks it once with a small state machine. Quoted fields handle `""` escapes and embedded commas and newlines. Each column is then summarised in one pass: non-empty count, whether every non-empty value is an integer, min/max/sum for integers, and the longest byte length for text.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    string s((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t n = s.size();
    size_t i = 0;
    vector<vector<string>> recs;

    while (i < n) {
        vector<string> f;
        while (true) {
            string v;
            if (i < n && s[i] == '"') {
                i++;
                while (i < n) {
                    if (s[i] == '"') {
                        if (i + 1 < n && s[i + 1] == '"') {
                            v += '"';
                            i += 2;
                        } else {
                            i++;
                            break;
                        }
                    } else {
                        v += s[i];
                        i++;
                    }
                }
            } else {
                while (i < n && s[i] != ',' && s[i] != '\n') {
                    v += s[i];
                    i++;
                }
            }
            f.push_back(std::move(v));
            if (i >= n) break;
            if (s[i] == ',') {
                i++;
                continue;
            }
            // newline
            i++;
            break;
        }
        recs.push_back(std::move(f));
    }

    if (recs.empty()) return 0;

    const vector<string>& header = recs[0];
    size_t ncols = header.size();

    for (size_t c = 0; c < ncols; c++) {
        long long cnt = 0;
        bool allInt = true;
        long long mn = 0, mx = 0, sum = 0;
        bool firstInt = true;
        size_t maxlen = 0;

        for (size_t r = 1; r < recs.size(); r++) {
            if (c >= recs[r].size()) continue;
            const string& v = recs[r][c];
            if (v.empty()) continue;
            cnt++;
            if (v.size() > maxlen) maxlen = v.size();
            if (allInt) {
                size_t p = 0;
                bool neg = false;
                if (v[0] == '-') {
                    neg = true;
                    p = 1;
                }
                if (p >= v.size()) {
                    allInt = false;
                    continue;
                }
                bool ok = true;
                long long val = 0;
                for (size_t q = p; q < v.size(); q++) {
                    if (v[q] < '0' || v[q] > '9') {
                        ok = false;
                        break;
                    }
                    val = val * 10 + (v[q] - '0');
                }
                if (!ok) {
                    allInt = false;
                    continue;
                }
                if (neg) val = -val;
                sum += val;
                if (firstInt) {
                    mn = mx = val;
                    firstInt = false;
                } else {
                    mn = min(mn, val);
                    mx = max(mx, val);
                }
            }
        }

        if (cnt == 0) {
            cout << header[c] << ": empty\n";
        } else if (allInt) {
            cout << header[c] << ": int count=" << cnt << " min=" << mn
                 << " max=" << mx << " sum=" << sum << "\n";
        } else {
            cout << header[c] << ": text count=" << cnt << " maxlen=" << maxlen << "\n";
        }
    }

    return 0;
}
```