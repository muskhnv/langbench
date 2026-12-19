#include <algorithm>
#include <cctype>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <queue>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;

struct Col {
    long long cnt = 0, mn = LLONG_MAX, mx = LLONG_MIN, sum = 0;
    size_t maxlen = 0;
    bool allInt = true;
};

static bool isInt(const string& v, long long& val) {
    size_t i = 0;
    bool neg = false;
    if (v[0] == '-') { neg = true; i = 1; }
    if (i >= v.size()) return false;
    long long x = 0;
    for (; i < v.size(); ++i) {
        char c = v[i];
        if (c < '0' || c > '9') return false;
        x = x * 10 + (c - '0');
    }
    val = neg ? -x : x;
    return true;
}

int main() {
    std::string in((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t n = in.size(), p = 0;
    // parse records
    vector<string> header;
    vector<Col> cols;
    bool first = true;
    vector<string> rec;
    string field;
    while (p < n) {
        rec.clear();
        // parse one record
        while (true) {
            field.clear();
            if (p < n && in[p] == '"') {
                ++p;
                while (p < n) {
                    if (in[p] == '"') {
                        if (p + 1 < n && in[p + 1] == '"') { field += '"'; p += 2; }
                        else { ++p; break; }
                    } else field += in[p++];
                }
            } else {
                while (p < n && in[p] != ',' && in[p] != '\n') field += in[p++];
            }
            rec.push_back(field);
            if (p < n && in[p] == ',') { ++p; continue; }
            if (p < n && in[p] == '\n') ++p;
            break;
        }
        if (first) {
            header = rec;
            cols.assign(header.size(), Col());
            first = false;
        } else {
            for (size_t i = 0; i < rec.size() && i < cols.size(); ++i) {
                const string& v = rec[i];
                if (v.empty()) continue;
                Col& c = cols[i];
                c.cnt++;
                c.maxlen = max(c.maxlen, v.size());
                if (c.allInt) {
                    long long x;
                    if (isInt(v, x)) {
                        c.mn = min(c.mn, x); c.mx = max(c.mx, x); c.sum += x;
                    } else c.allInt = false;
                }
            }
        }
    }
    string out;
    for (size_t i = 0; i < header.size(); ++i) {
        Col& c = cols[i];
        out += header[i];
        if (c.cnt == 0) out += ": empty\n";
        else if (c.allInt) {
            out += ": int count=" + to_string(c.cnt) + " min=" + to_string(c.mn) + " max=" + to_string(c.mx) + " sum=" + to_string(c.sum) + "\n";
        } else {
            out += ": text count=" + to_string(c.cnt) + " maxlen=" + to_string(c.maxlen) + "\n";
        }
    }
    fwrite(out.data(), 1, out.size(), stdout);
}
