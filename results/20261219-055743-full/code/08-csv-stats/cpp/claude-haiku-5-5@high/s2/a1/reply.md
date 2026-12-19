```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    string s((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t n = s.size();
    size_t i = 0;

    auto parseField = [&](string& out) {
        if (i < n && s[i] == '"') {
            i++;
            while (i < n) {
                if (s[i] == '"') {
                    if (i + 1 < n && s[i + 1] == '"') {
                        out += '"';
                        i += 2;
                    } else {
                        i++;
                        break;
                    }
                } else {
                    out += s[i];
                    i++;
                }
            }
        } else {
            while (i < n && s[i] != ',' && s[i] != '\n') {
                out += s[i];
                i++;
            }
        }
    };

    auto parseRecord = [&](vector<string>& rec) {
        rec.clear();
        while (true) {
            string f;
            parseField(f);
            rec.push_back(std::move(f));
            if (i < n && s[i] == ',') {
                i++;
                continue;
            }
            break;
        }
        if (i < n && s[i] == '\n') i++;
    };

    vector<string> header;
    if (n == 0) return 0;
    parseRecord(header);
    size_t cols = header.size();

    vector<long long> cnt(cols, 0), mn(cols, 0), mx(cols, 0), sum(cols, 0);
    vector<long long> maxlen(cols, 0);
    vector<bool> allInt(cols, true);
    vector<bool> initInt(cols, false);

    vector<string> rec;
    while (i < n) {
        parseRecord(rec);
        for (size_t c = 0; c < cols && c < rec.size(); c++) {
            const string& v = rec[c];
            maxlen[c] = max(maxlen[c], (long long)v.size());
            if (v.empty()) continue;
            cnt[c]++;
            if (allInt[c]) {
                size_t idx = 0;
                bool neg = false;
                if (v[0] == '-') {
                    neg = true;
                    idx = 1;
                }
                bool ok = idx < v.size();
                for (size_t k = idx; k < v.size() && ok; k++) {
                    if (!isdigit((unsigned char)v[k])) ok = false;
                }
                if (!ok) {
                    allInt[c] = false;
                } else {
                    long long val = 0;
                    for (size_t k = idx; k < v.size(); k++) {
                        val = val * 10 + (v[k] - '0');
                    }
                    if (neg) val = -val;
                    if (!initInt[c]) {
                        initInt[c] = true;
                        mn[c] = mx[c] = val;
                    } else {
                        mn[c] = min(mn[c], val);
                        mx[c] = max(mx[c], val);
                    }
                    sum[c] += val;
                }
            }
        }
    }

    string out;
    for (size_t c = 0; c < cols; c++) {
        out += header[c];
        if (cnt[c] == 0) {
            out += ": empty\n";
        } else if (allInt[c]) {
            out += ": int count=" + to_string(cnt[c]) +
                   " min=" + to_string(mn[c]) +
                   " max=" + to_string(mx[c]) +
                   " sum=" + to_string(sum[c]) + "\n";
        } else {
            out += ": text count=" + to_string(cnt[c]) +
                   " maxlen=" + to_string(maxlen[c]) + "\n";
        }
    }
    cout << out;
    return 0;
}
```