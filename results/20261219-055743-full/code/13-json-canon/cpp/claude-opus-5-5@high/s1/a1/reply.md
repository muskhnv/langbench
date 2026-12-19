The program parses the whole input once, left to right, with a recursive descent parser. It builds a tree and records the first surrogate problem and the first duplicate key along the way.

**Syntax errors.** The parser stops at the first byte that cannot continue a valid JSON text and reports its offset, or the input length if the input ends early. A few properties make this offset equal to the longest valid prefix:
- **Non-ASCII bytes.** The input is valid UTF-8, so a non-ASCII byte outside a string is always rejected at its first byte.
- **Numbers.** A number only consumes what its grammar allows. The caller then rejects whatever follows: `01` fails at the `1`, and `[1.]` fails at the `]`.
- **Keywords.** These are matched byte by byte, so `nul` followed by a wrong byte fails at that byte.

**Surrogates.** A high-surrogate escape is held as "pending" until the next character of the string is seen.
- If that next character is a `\u` escape with a low surrogate, the two form a pair.
- Anything else, including the end of the string, makes the pending escape unpaired.
- A low surrogate that is not consumed by a pair is also unpaired.

Because parsing goes left to right, the first unpaired escape recorded is the earliest in the input.

**Duplicates.** Each object keeps its decoded keys in a set. A key is checked against the set when it is parsed, so the first repeat found also has the earliest second occurrence in the input. This holds for nested objects too.

**Canonical output.**
- Keys are stored decoded as UTF-8.
- `std::string` comparison treats bytes as unsigned, which gives Unicode code point order.
- Numbers are copied from the input unchanged.
- Strings are re-escaped exactly as the task specifies.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Node {
    int type; // 0 obj,1 arr,2 str,3 num,4 lit
    string text; // decoded string, raw number, literal
    vector<pair<string,Node*>> mem;
    vector<Node*> arr;
};

static string s;
static size_t n, pos_;
static long long surErr = -1;
static bool dupFound = false;
static string dupKey;

struct Fail { size_t off; };
[[noreturn]] static void fail(size_t p) { throw Fail{p}; }

static void ws() {
    while (pos_ < n && (s[pos_] == ' ' || s[pos_] == '\t' || s[pos_] == '\n')) pos_++;
}
static void appendUtf8(string &out, uint32_t cp) {
    if (cp < 0x80) out += (char)cp;
    else if (cp < 0x800) { out += (char)(0xC0 | (cp >> 6)); out += (char)(0x80 | (cp & 0x3F)); }
    else if (cp < 0x10000) { out += (char)(0xE0 | (cp >> 12)); out += (char)(0x80 | ((cp >> 6) & 0x3F)); out += (char)(0x80 | (cp & 0x3F)); }
    else { out += (char)(0xF0 | (cp >> 18)); out += (char)(0x80 | ((cp >> 12) & 0x3F)); out += (char)(0x80 | ((cp >> 6) & 0x3F)); out += (char)(0x80 | (cp & 0x3F)); }
}
static void recSur(size_t p) { if (surErr < 0 || (long long)p < surErr) surErr = (long long)p; }
static int hexv(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
static string parseString() {
    // at '"'
    pos_++;
    string out;
    bool pend = false; uint32_t pendV = 0; size_t pendPos = 0;
    auto flushPend = [&]() {
        if (pend) { recSur(pendPos); appendUtf8(out, pendV); pend = false; }
    };
    while (true) {
        if (pos_ >= n) fail(n);
        unsigned char c = s[pos_];
        if (c == '"') { flushPend(); pos_++; break; }
        if (c == '\\') {
            size_t bs = pos_;
            pos_++;
            if (pos_ >= n) fail(n);
            char e = s[pos_];
            uint32_t v;
            switch (e) {
                case '"': v = '"'; break;
                case '\\': v = '\\'; break;
                case '/': v = '/'; break;
                case 'b': v = 8; break;
                case 'f': v = 12; break;
                case 'n': v = 10; break;
                case 'r': v = 13; break;
                case 't': v = 9; break;
                case 'u': {
                    v = 0;
                    for (int k = 0; k < 4; k++) {
                        pos_++;
                        if (pos_ >= n) fail(n);
                        int h = hexv(s[pos_]);
                        if (h < 0) fail(pos_);
                        v = v * 16 + h;
                    }
                    pos_++;
                    if (v >= 0xDC00 && v <= 0xDFFF) {
                        if (pend) {
                            uint32_t cp = 0x10000 + (pendV - 0xD800) * 0x400 + (v - 0xDC00);
                            appendUtf8(out, cp);
                            pend = false;
                        } else {
                            recSur(bs); appendUtf8(out, v);
                        }
                    } else if (v >= 0xD800 && v <= 0xDBFF) {
                        flushPend();
                        pend = true; pendV = v; pendPos = bs;
                    } else {
                        flushPend();
                        appendUtf8(out, v);
                    }
                    continue;
                }
                default: fail(pos_);
            }
            pos_++;
            flushPend();
            out += (char)v;
            continue;
        }
        if (c < 0x20) fail(pos_);
        flushPend();
        out += (char)c;
        pos_++;
    }
    return out;
}
static bool isDig(size_t p) { return p < n && s[p] >= '0' && s[p] <= '9'; }

static Node* parseValue() {
    if (pos_ >= n) fail(n);
    char c = s[pos_];
    Node *nd = new Node();
    if (c == '{') {
        nd->type = 0;
        pos_++;
        ws();
        if (pos_ < n && s[pos_] == '}') { pos_++; return nd; }
        set<string> seen;
        while (true) {
            if (pos_ >= n) fail(n);
            if (s[pos_] != '"') fail(pos_);
            string k = parseString();
            if (!dupFound && seen.count(k)) { dupFound = true; dupKey = k; }
            seen.insert(k);
            ws();
            if (pos_ >= n) fail(n);
            if (s[pos_] != ':') fail(pos_);
            pos_++;
            ws();
            Node *v = parseValue();
            nd->mem.push_back({k, v});
            ws();
            if (pos_ >= n) fail(n);
            if (s[pos_] == ',') { pos_++; ws(); continue; }
            if (s[pos_] == '}') { pos_++; break; }
            fail(pos_);
        }
        return nd;
    }
    if (c == '[') {
        nd->type = 1;
        pos_++;
        ws();
        if (pos_ < n && s[pos_] == ']') { pos_++; return nd; }
        while (true) {
            nd->arr.push_back(parseValue());
            ws();
            if (pos_ >= n) fail(n);
            if (s[pos_] == ',') { pos_++; ws(); continue; }
            if (s[pos_] == ']') { pos_++; break; }
            fail(pos_);
        }
        return nd;
    }
    if (c == '"') {
        nd->type = 2;
        nd->text = parseString();
        return nd;
    }
    if (c == '-' || (c >= '0' && c <= '9')) {
        nd->type = 3;
        size_t st = pos_;
        if (s[pos_] == '-') pos_++;
        if (pos_ >= n) fail(n);
        if (s[pos_] == '0') pos_++;
        else if (s[pos_] >= '1' && s[pos_] <= '9') { while (isDig(pos_)) pos_++; }
        else fail(pos_);
        if (pos_ < n && s[pos_] == '.') {
            pos_++;
            if (pos_ >= n) fail(n);
            if (!isDig(pos_)) fail(pos_);
            while (isDig(pos_)) pos_++;
        }
        if (pos_ < n && (s[pos_] == 'e' || s[pos_] == 'E')) {
            pos_++;
            if (pos_ < n && (s[pos_] == '+' || s[pos_] == '-')) pos_++;
            if (pos_ >= n) fail(n);
            if (!isDig(pos_)) fail(pos_);
            while (isDig(pos_)) pos_++;
        }
        nd->text = s.substr(st, pos_ - st);
        return nd;
    }
    const char *kw = nullptr;
    if (c == 't') kw = "true";
    else if (c == 'f') kw = "false";
    else if (c == 'n') kw = "null";
    else fail(pos_);
    nd->type = 4;
    nd->text = kw;
    for (size_t i = 0; kw[i]; i++) {
        if (pos_ >= n) fail(n);
        if (s[pos_] != kw[i]) fail(pos_);
        pos_++;
    }
    return nd;
}

static void writeStr(string &o, const string &t) {
    o += '"';
    static const char *hx = "0123456789abcdef";
    for (unsigned char c : t) {
        switch (c) {
            case '"': o += "\\\""; break;
            case '\\': o += "\\\\"; break;
            case 8: o += "\\b"; break;
            case 12: o += "\\f"; break;
            case 10: o += "\\n"; break;
            case 13: o += "\\r"; break;
            case 9: o += "\\t"; break;
            default:
                if (c < 0x20) { o += "\\u00"; o += hx[c >> 4]; o += hx[c & 15]; }
                else o += (char)c;
        }
    }
    o += '"';
}
static void writeNode(string &o, Node *nd) {
    switch (nd->type) {
        case 0: {
            sort(nd->mem.begin(), nd->mem.end(), [](const pair<string,Node*>&a, const pair<string,Node*>&b){ return a.first < b.first; });
            o += '{';
            bool first = true;
            for (auto &m : nd->mem) {
                if (!first) o += ',';
                first = false;
                writeStr(o, m.first);
                o += ':';
                writeNode(o, m.second);
            }
            o += '}';
            break;
        }
        case 1: {
            o += '[';
            for (size_t i = 0; i < nd->arr.size(); i++) {
                if (i) o += ',';
                writeNode(o, nd->arr[i]);
            }
            o += ']';
            break;
        }
        case 2: writeStr(o, nd->text); break;
        default: o += nd->text;
    }
}

int main() {
    std::ios::sync_with_stdio(false);
    stringstream ss;
    ss << cin.rdbuf();
    s = ss.str();
    n = s.size();
    pos_ = 0;
    Node *root = nullptr;
    try {
        ws();
        root = parseValue();
        ws();
        if (pos_ < n) fail(pos_);
    } catch (Fail &f) {
        printf("ERROR %zu\n", f.off);
        return 0;
    }
    if (surErr >= 0) { printf("SURROGATE %lld\n", surErr); return 0; }
    if (dupFound) {
        string o = "DUPLICATE ";
        writeStr(o, dupKey);
        o += '\n';
        fwrite(o.data(), 1, o.size(), stdout);
        return 0;
    }
    string o;
    writeNode(o, root);
    o += '\n';
    fwrite(o.data(), 1, o.size(), stdout);
    return 0;
}
```