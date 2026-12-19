The program reads the whole input into memory and parses it with a small state machine. Each column's statistics are updated as each record is completed.

**Parsing.** Records are read one at a time. A field starting with `"` is quoted: characters are copied until a `"` that is not followed by another `"`, and `""` becomes one `"`. Commas and newlines inside quotes are kept as part of the value. Any other field is read up to the next `,`, `\n` or end of input. After a field:
- A `,` means another field follows. That field is parsed even if the input ends right there, so a trailing empty field at end of input is not lost.
- A `\n` or end of input ends the record.

Because parsing stops when the position reaches the end of input, a final `\n` does not create an extra record.

**Per-column statistics.** For each column the program tracks:
- the number of non-empty values;
- the longest value length, measured after unquoting;
- whether every non-empty value is an integer;
- the minimum, maximum and sum of the integers.

**Integer check.** A value counts as an integer if it is an optional `-` followed by at least one digit. It is converted digit by digit. Leading zeros add nothing, and values are within ±10^12, so a long run of zeros cannot overflow. This also means `007` is stored as 7 and `-0` as 0.

**Output.** For each column:
- `empty` if the count is zero;
- otherwise `int` if every non-empty value was an integer;
- otherwise `text`.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main(){
    std::string s((std::istreambuf_iterator<char>(cin)), std::istreambuf_iterator<char>());
    size_t n = s.size(), i = 0;
    vector<string> header;
    bool haveHeader = false;
    size_t C = 0;
    vector<long long> cnt, mn, mx, sm, maxlen;
    vector<bool> allInt;

    auto parseField = [&](string &out){
        out.clear();
        if (i < n && s[i] == '"') {
            i++;
            while (i < n) {
                if (s[i] == '"') {
                    if (i + 1 < n && s[i+1] == '"') { out.push_back('"'); i += 2; }
                    else { i++; break; }
                } else out.push_back(s[i++]);
            }
        } else {
            while (i < n && s[i] != ',' && s[i] != '\n') out.push_back(s[i++]);
        }
    };

    while (i < n) {
        vector<string> rec;
        string f;
        while (true) {
            parseField(f);
            rec.push_back(f);
            if (i < n && s[i] == ',') { i++; continue; }
            if (i < n && s[i] == '\n') { i++; }
            break;
        }
        if (!haveHeader) {
            header = rec; haveHeader = true; C = header.size();
            cnt.assign(C, 0); mn.assign(C, LLONG_MAX); mx.assign(C, LLONG_MIN);
            sm.assign(C, 0); maxlen.assign(C, 0); allInt.assign(C, true);
            continue;
        }
        for (size_t c = 0; c < C && c < rec.size(); c++) {
            const string &v = rec[c];
            maxlen[c] = max<long long>(maxlen[c], (long long)v.size());
            if (v.empty()) continue;
            cnt[c]++;
            if (!allInt[c]) continue;
            size_t p = 0; bool neg = false;
            if (v[0] == '-') { neg = true; p = 1; }
            if (p >= v.size()) { allInt[c] = false; continue; }
            long long val = 0; bool ok = true;
            for (size_t k = p; k < v.size(); k++) {
                if (v[k] < '0' || v[k] > '9') { ok = false; break; }
                val = val * 10 + (v[k] - '0');
            }
            if (!ok) { allInt[c] = false; continue; }
            if (neg) val = -val;
            mn[c] = min(mn[c], val); mx[c] = max(mx[c], val); sm[c] += val;
        }
    }

    string out;
    for (size_t c = 0; c < C; c++) {
        out += header[c] + ": ";
        if (cnt[c] == 0) out += "empty";
        else if (allInt[c]) {
            out += "int count=" + to_string(cnt[c]) + " min=" + to_string(mn[c]) +
                   " max=" + to_string(mx[c]) + " sum=" + to_string(sm[c]);
        } else {
            out += "text count=" + to_string(cnt[c]) + " maxlen=" + to_string(maxlen[c]);
        }
        out += "\n";
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```