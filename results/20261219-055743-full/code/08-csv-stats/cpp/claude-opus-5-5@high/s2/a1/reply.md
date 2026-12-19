The approach is a single pass over the whole input with a small CSV state machine, updating per-column statistics as each field is read.

**Parsing**
- The input is read in one piece, and records are parsed one at a time.
- **Quoted fields:** everything up to the closing quote is taken literally, including commas and newlines. A doubled `""` becomes one `"`.
- **Unquoted fields:** these run until the next `,` or `\n`.
- **End of field:** a `,` means another field follows, even if it is empty and at the very end of the input. A `\n` or the end of input ends the record.
- **Trailing newline:** after a `\n`, parsing stops if the input has ended. So a final newline does not create an empty record.

**Statistics per column**
- `count` is the number of non-empty values.
- `maxlen` is the longest value length after unquoting.
- A flag records whether every non-empty value is an integer. An integer is an optional `-` followed by one or more digits.
- While all values remain integers, the program keeps the min, max and sum.
- Integer values are built digit by digit. Leading zeros add nothing, so `007` becomes 7. Applying the sign afterwards turns `-0` into 0, which prints as `0`.
- At output time, a column with `count == 0` prints as `empty`. Otherwise it prints as `int` or `text` depending on the flag.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Col {
    long long cnt = 0;
    size_t maxlen = 0;
    bool allInt = true;
    long long mn = LLONG_MAX, mx = LLONG_MIN, sum = 0;
};

static bool parseInt(const string& v, long long& out) {
    size_t i = 0;
    bool neg = false;
    if (i < v.size() && v[i] == '-') { neg = true; i++; }
    if (i >= v.size()) return false;
    long long x = 0;
    for (; i < v.size(); i++) {
        if (v[i] < '0' || v[i] > '9') return false;
        x = x * 10 + (v[i] - '0');
    }
    out = neg ? -x : x;
    return true;
}

int main() {
    string s((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t n = s.size(), i = 0;
    vector<string> header;
    vector<Col> cols;
    bool first = true;
    while (i < n) {
        vector<string> rec;
        while (true) {
            string f;
            if (i < n && s[i] == '"') {
                i++;
                while (i < n) {
                    if (s[i] == '"') {
                        if (i + 1 < n && s[i + 1] == '"') { f += '"'; i += 2; }
                        else { i++; break; }
                    } else f += s[i++];
                }
            } else {
                while (i < n && s[i] != ',' && s[i] != '\n') f += s[i++];
            }
            rec.push_back(move(f));
            if (i < n && s[i] == ',') { i++; continue; }
            if (i < n && s[i] == '\n') i++;
            break;
        }
        if (first) {
            header = rec;
            cols.assign(header.size(), Col());
            first = false;
        } else {
            for (size_t c = 0; c < rec.size() && c < cols.size(); c++) {
                const string& v = rec[c];
                Col& col = cols[c];
                col.maxlen = max(col.maxlen, v.size());
                if (v.empty()) continue;
                col.cnt++;
                long long x;
                if (col.allInt && parseInt(v, x)) {
                    col.mn = min(col.mn, x);
                    col.mx = max(col.mx, x);
                    col.sum += x;
                } else col.allInt = false;
            }
        }
    }
    string out;
    for (size_t c = 0; c < header.size(); c++) {
        Col& col = cols[c];
        out += header[c] + ": ";
        if (col.cnt == 0) out += "empty";
        else if (col.allInt)
            out += "int count=" + to_string(col.cnt) + " min=" + to_string(col.mn) +
                   " max=" + to_string(col.mx) + " sum=" + to_string(col.sum);
        else
            out += "text count=" + to_string(col.cnt) + " maxlen=" + to_string(col.maxlen);
        out += '\n';
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```