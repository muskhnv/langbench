The program is a single left-to-right recursive-descent parser. It first builds a tree and records any surrogate or duplicate-key problem. After the parse it applies the checks in the required order.

**Syntax errors.** At every point the grammar is deterministic from the next byte, so the parser fails exactly at the first byte that cannot continue any valid JSON text. That byte's offset is the length of the longest valid prefix. Cases:
- After `0`, a digit is rejected by whatever follows the value. For `01` the top level sees `1` at offset 1.
- After `1.`, a digit is required, so `]` fails at its own offset.
- After `,` in an array, a value must start, so `]` fails there.
- Keywords are matched byte by byte, so `nul]` fails at offset 3.
- Running out of input fails at the input length.
- A raw control character inside a string fails at its own offset. This includes the final line feed.
- A BOM at the start is not a valid value start, so it fails at offset 0.

**Surrogates.** While decoding `\u` escapes, the parser keeps at most one pending high surrogate.
- A pending high followed immediately by a low-surrogate escape forms a pair.
- A pending high followed by anything else is unpaired: another escape, a raw character, or the end of the string.
- A low surrogate with no pending high is unpaired.

Problems are found in offset order, so the first one recorded is the earliest.

**Duplicate keys.** Each object keeps a set of its decoded keys. Because parsing runs left to right, the first duplicate detected is the one whose second occurrence starts earliest, even when it sits inside a nested object.

**Canonical output.**
- Decoded strings are stored as UTF-8, so sorting keys by unsigned byte comparison gives Unicode code point order.
- Numbers keep their original text.
- Strings are re-escaped exactly as specified.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Node {
    int type; // 0 obj,1 arr,2 str,3 raw(number/literal)
    string text;
    vector<Node> ch;
    vector<string> keys;
};

static string s;
static size_t p, n;
static long long surOff = -1;
static bool hasDup = false;
static string dupKey;

static inline int peek() { return p < n ? (unsigned char)s[p] : -1; }
[[noreturn]] static void fail() { throw (long long)p; }

static void ws() {
    while (p < n && (s[p] == ' ' || s[p] == '\t' || s[p] == '\n')) p++;
}

static void putUtf8(string& o, uint32_t c) {
    if (c < 0x80) o += (char)c;
    else if (c < 0x800) { o += (char)(0xC0 | (c >> 6)); o += (char)(0x80 | (c & 63)); }
    else if (c < 0x10000) { o += (char)(0xE0 | (c >> 12)); o += (char)(0x80 | ((c >> 6) & 63)); o += (char)(0x80 | (c & 63)); }
    else { o += (char)(0xF0 | (c >> 18)); o += (char)(0x80 | ((c >> 12) & 63)); o += (char)(0x80 | ((c >> 6) & 63)); o += (char)(0x80 | (c & 63)); }
}

static void recSur(long long off) {
    if (surOff < 0 || off < surOff) surOff = off;
}

static string parseString() {
    // at '"'
    p++;
    string out;
    bool pend = false; long long pendOff = 0; uint32_t pendV = 0;
    (void)pendV;
    while (true) {
        int c = peek();
        if (c == -1) fail();
        if (c == '"') { p++; break; }
        if (c < 0x20) fail();
        if (c == '\\') {
            long long esc = p;
            p++;
            int e = peek();
            if (e == 'u') {
                p++;
                uint32_t v = 0;
                for (int i = 0; i < 4; i++) {
                    int h = peek();
                    int d;
                    if (h >= '0' && h <= '9') d = h - '0';
                    else if (h >= 'a' && h <= 'f') d = h - 'a' + 10;
                    else if (h >= 'A' && h <= 'F') d = h - 'A' + 10;
                    else fail();
                    v = v * 16 + d;
                    p++;
                }
                if (pend) {
                    if (v >= 0xDC00 && v <= 0xDFFF) {
                        uint32_t cp = 0x10000 + (pendV - 0xD800) * 0x400 + (v - 0xDC00);
                        putUtf8(out, cp);
                        pend = false;
                        continue;
                    } else {
                        recSur(pendOff);
                        pend = false;
                    }
                }
                if (v >= 0xD800 && v <= 0xDBFF) {
                    pend = true; pendOff = esc; pendV = v;
                } else if (v >= 0xDC00 && v <= 0xDFFF) {
                    recSur(esc);
                } else {
                    putUtf8(out, v);
                }
                continue;
            }
            char r;
            switch (e) {
                case '"': r = '"'; break;
                case '\\': r = '\\'; break;
                case '/': r = '/'; break;
                case 'b': r = '\b'; break;
                case 'f': r = '\f'; break;
                case 'n': r = '\n'; break;
                case 'r': r = '\r'; break;
                case 't': r = '\t'; break;
                default: fail();
            }
            p++;
            if (pend) { recSur(pendOff); pend = false; }
            out += r;
            continue;
        }
        if (pend) { recSur(pendOff); pend = false; }
        out += (char)c;
        p++;
    }
    if (pend) recSur(pendOff);
    return out;
}

static void parseValue(Node& nd);

static void expectLit(const char* lit, Node& nd) {
    size_t st = p;
    for (const char* q = lit; *q; q++) {
        if (peek() != (unsigned char)*q) fail();
        p++;
    }
    nd.type = 3;
    nd.text = s.substr(st, p - st);
}

static bool isDig(int c) { return c >= '0' && c <= '9'; }

static void parseNumber(Node& nd) {
    size_t st = p;
    if (peek() == '-') p++;
    if (peek() == '0') p++;
    else if (peek() >= '1' && peek() <= '9') { while (isDig(peek())) p++; }
    else fail();
    if (peek() == '.') {
        p++;
        if (!isDig(peek())) fail();
        while (isDig(peek())) p++;
    }
    if (peek() == 'e' || peek() == 'E') {
        p++;
        if (peek() == '+' || peek() == '-') p++;
        if (!isDig(peek())) fail();
        while (isDig(peek())) p++;
    }
    nd.type = 3;
    nd.text = s.substr(st, p - st);
}

static void parseObject(Node& nd) {
    nd.type = 0;
    p++;
    ws();
    if (peek() == '}') { p++; return; }
    unordered_set<string> seen;
    while (true) {
        if (peek() != '"') fail();
        string k = parseString();
        if (!hasDup) {
            if (!seen.insert(k).second) { hasDup = true; dupKey = k; }
        }
        ws();
        if (peek() != ':') fail();
        p++;
        ws();
        nd.keys.push_back(k);
        nd.ch.emplace_back();
        parseValue(nd.ch.back());
        ws();
        int c = peek();
        if (c == ',') { p++; ws(); continue; }
        if (c == '}') { p++; return; }
        fail();
    }
}

static void parseArray(Node& nd) {
    nd.type = 1;
    p++;
    ws();
    if (peek() == ']') { p++; return; }
    while (true) {
        nd.ch.emplace_back();
        parseValue(nd.ch.back());
        ws();
        int c = peek();
        if (c == ',') { p++; ws(); continue; }
        if (c == ']') { p++; return; }
        fail();
    }
}

static void parseValue(Node& nd) {
    int c = peek();
    if (c == '{') parseObject(nd);
    else if (c == '[') parseArray(nd);
    else if (c == '"') { nd.type = 2; nd.text = parseString(); }
    else if (c == '-' || isDig(c)) parseNumber(nd);
    else if (c == 't') expectLit("true", nd);
    else if (c == 'f') expectLit("false", nd);
    else if (c == 'n') expectLit("null", nd);
    else fail();
}

static void writeStr(string& o, const string& t) {
    o += '"';
    static const char* hx = "0123456789abcdef";
    for (char ch : t) {
        unsigned char c = ch;
        if (c == '"') o += "\\\"";
        else if (c == '\\') o += "\\\\";
        else if (c == '\b') o += "\\b";
        else if (c == '\f') o += "\\f";
        else if (c == '\n') o += "\\n";
        else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
        else if (c < 0x20) { o += "\\u00"; o += hx[c >> 4]; o += hx[c & 15]; }
        else o += ch;
    }
    o += '"';
}

static bool byteLess(const string& a, const string& b) {
    size_t m = min(a.size(), b.size());
    int r = memcmp(a.data(), b.data(), m);
    if (r != 0) return r < 0;
    return a.size() < b.size();
}

static void emit(string& o, const Node& nd) {
    if (nd.type == 3) o += nd.text;
    else if (nd.type == 2) writeStr(o, nd.text);
    else if (nd.type == 1) {
        o += '[';
        for (size_t i = 0; i < nd.ch.size(); i++) {
            if (i) o += ',';
            emit(o, nd.ch[i]);
        }
        o += ']';
    } else {
        vector<size_t> idx(nd.ch.size());
        iota(idx.begin(), idx.end(), 0);
        sort(idx.begin(), idx.end(), [&](size_t a, size_t b) { return byteLess(nd.keys[a], nd.keys[b]); });
        o += '{';
        for (size_t i = 0; i < idx.size(); i++) {
            if (i) o += ',';
            writeStr(o, nd.keys[idx[i]]);
            o += ':';
            emit(o, nd.ch[idx[i]]);
        }
        o += '}';
    }
}

int main() {
    s.assign(istreambuf_iterator<char>(cin), istreambuf_iterator<char>());
    n = s.size();
    p = 0;
    Node root;
    try {
        ws();
        parseValue(root);
        ws();
        if (p != n) fail();
    } catch (long long off) {
        printf("ERROR %lld\n", off);
        return 0;
    }
    if (surOff >= 0) {
        printf("SURROGATE %lld\n", surOff);
        return 0;
    }
    if (hasDup) {
        string o = "DUPLICATE ";
        writeStr(o, dupKey);
        o += '\n';
        fwrite(o.data(), 1, o.size(), stdout);
        return 0;
    }
    string o;
    emit(o, root);
    o += '\n';
    fwrite(o.data(), 1, o.size(), stdout);
    return 0;
}
```