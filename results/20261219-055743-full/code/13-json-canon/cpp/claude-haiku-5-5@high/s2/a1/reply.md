```cpp
#include <bits/stdc++.h>
using namespace std;

static string s;
static size_t n;
static size_t p;

struct PErr { size_t pos; };

[[noreturn]] void fail(size_t pos) { throw PErr{pos}; }

static long long surrPos = -1;
static long long dupPos = -1;
static string dupKey;

struct Node {
    char type = 0;          // 'o' object, 'a' array, 's' string, 'n' number, 't','f','z' literals
    string str;             // decoded string or raw number text
    vector<string> keys;    // object keys (decoded)
    vector<Node> kids;      // object values or array elements
};

static bool isHex(char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}
static uint32_t hexv(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return c - 'A' + 10;
}

static void skipws() {
    while (p < n && (s[p] == ' ' || s[p] == '\t' || s[p] == '\n')) p++;
}

static void putUtf8(string& o, uint32_t cp) {
    if (cp < 0x80) {
        o += char(cp);
    } else if (cp < 0x800) {
        o += char(0xC0 | (cp >> 6));
        o += char(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        o += char(0xE0 | (cp >> 12));
        o += char(0x80 | ((cp >> 6) & 0x3F));
        o += char(0x80 | (cp & 0x3F));
    } else {
        o += char(0xF0 | (cp >> 18));
        o += char(0x80 | ((cp >> 12) & 0x3F));
        o += char(0x80 | ((cp >> 6) & 0x3F));
        o += char(0x80 | (cp & 0x3F));
    }
}

static bool hex4at(size_t pos, uint32_t& w) {
    if (pos + 4 > n) return false;
    uint32_t v = 0;
    for (int i = 0; i < 4; i++) {
        if (!isHex(s[pos + i])) return false;
        v = v * 16 + hexv(s[pos + i]);
    }
    w = v;
    return true;
}

static void recordSurr(size_t bs) {
    if (surrPos < 0 || (long long)bs < surrPos) surrPos = (long long)bs;
}

static string parseString() {
    // assumes s[p] == '"'
    p++;
    string out;
    while (true) {
        if (p >= n) fail(n);
        unsigned char c = s[p];
        if (c == '"') {
            p++;
            return out;
        }
        if (c == '\\') {
            size_t bs = p;
            p++;
            if (p >= n) fail(n);
            char e = s[p];
            switch (e) {
                case '"': out += '"'; p++; break;
                case '\\': out += '\\'; p++; break;
                case '/': out += '/'; p++; break;
                case 'b': out += '\b'; p++; break;
                case 'f': out += '\f'; p++; break;
                case 'n': out += '\n'; p++; break;
                case 'r': out += '\r'; p++; break;
                case 't': out += '\t'; p++; break;
                case 'u': {
                    p++;
                    uint32_t v = 0;
                    for (int i = 0; i < 4; i++) {
                        if (p >= n) fail(n);
                        if (!isHex(s[p])) fail(p);
                        v = v * 16 + hexv(s[p]);
                        p++;
                    }
                    if (v >= 0xD800 && v <= 0xDBFF) {
                        uint32_t w = 0;
                        if (p + 1 < n && s[p] == '\\' && s[p + 1] == 'u' &&
                            hex4at(p + 2, w) && w >= 0xDC00 && w <= 0xDFFF) {
                            uint32_t cp = 0x10000 + (v - 0xD800) * 0x400 + (w - 0xDC00);
                            putUtf8(out, cp);
                            p += 6;
                        } else {
                            recordSurr(bs);
                            putUtf8(out, v);
                        }
                    } else if (v >= 0xDC00 && v <= 0xDFFF) {
                        recordSurr(bs);
                        putUtf8(out, v);
                    } else {
                        putUtf8(out, v);
                    }
                    break;
                }
                default:
                    fail(p);
            }
            continue;
        }
        if (c < 0x20) fail(p);
        out += char(c);
        p++;
    }
}

static bool isDigit(char c) { return c >= '0' && c <= '9'; }

static string parseNumber() {
    size_t st = p;
    if (s[p] == '-') p++;
    if (p >= n) fail(n);
    if (s[p] == '0') {
        p++;
    } else if (s[p] >= '1' && s[p] <= '9') {
        while (p < n && isDigit(s[p])) p++;
    } else {
        fail(p);
    }
    if (p < n && s[p] == '.') {
        p++;
        if (p >= n) fail(n);
        if (!isDigit(s[p])) fail(p);
        while (p < n && isDigit(s[p])) p++;
    }
    if (p < n && (s[p] == 'e' || s[p] == 'E')) {
        p++;
        if (p < n && (s[p] == '+' || s[p] == '-')) p++;
        if (p >= n) fail(n);
        if (!isDigit(s[p])) fail(p);
        while (p < n && isDigit(s[p])) p++;
    }
    return s.substr(st, p - st);
}

static void matchLiteral(const char* lit) {
    for (const char* q = lit; *q; q++) {
        if (p >= n) fail(n);
        if (s[p] != *q) fail(p);
        p++;
    }
}

static Node parseValue() {
    if (p >= n) fail(n);
    char c = s[p];
    Node nd;
    if (c == '{') {
        nd.type = 'o';
        p++;
        skipws();
        if (p < n && s[p] == '}') {
            p++;
            return nd;
        }
        set<string> seen;
        while (true) {
            if (p >= n) fail(n);
            if (s[p] != '"') fail(p);
            size_t ks = p;
            string key = parseString();
            if (!seen.insert(key).second) {
                if (dupPos < 0 || (long long)ks < dupPos) {
                    dupPos = (long long)ks;
                    dupKey = key;
                }
            }
            skipws();
            if (p >= n) fail(n);
            if (s[p] != ':') fail(p);
            p++;
            skipws();
            Node v = parseValue();
            nd.keys.push_back(move(key));
            nd.kids.push_back(move(v));
            skipws();
            if (p >= n) fail(n);
            if (s[p] == ',') {
                p++;
                skipws();
                continue;
            }
            if (s[p] == '}') {
                p++;
                break;
            }
            fail(p);
        }
        return nd;
    }
    if (c == '[') {
        nd.type = 'a';
        p++;
        skipws();
        if (p < n && s[p] == ']') {
            p++;
            return nd;
        }
        while (true) {
            Node v = parseValue();
            nd.kids.push_back(move(v));
            skipws();
            if (p >= n) fail(n);
            if (s[p] == ',') {
                p++;
                skipws();
                continue;
            }
            if (s[p] == ']') {
                p++;
                break;
            }
            fail(p);
        }
        return nd;
    }
    if (c == '"') {
        nd.type = 's';
        nd.str = parseString();
        return nd;
    }
    if (c == '-' || isDigit(c)) {
        nd.type = 'n';
        nd.str = parseNumber();
        return nd;
    }
    if (c == 't') {
        matchLiteral("true");
        nd.type = 't';
        return nd;
    }
    if (c == 'f') {
        matchLiteral("false");
        nd.type = 'f';
        return nd;
    }
    if (c == 'n') {
        matchLiteral("null");
        nd.type = 'z';
        return nd;
    }
    fail(p);
}

static void emitEscaped(const string& str, string& out) {
    out += '"';
    static const char* hexd = "0123456789abcdef";
    for (unsigned char c : str) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case 0x08: out += "\\b"; break;
            case 0x0C: out += "\\f"; break;
            case 0x0A: out += "\\n"; break;
            case 0x0D: out += "\\r"; break;
            case 0x09: out += "\\t"; break;
            default:
                if (c < 0x20) {
                    out += "\\u00";
                    out += hexd[c >> 4];
                    out += hexd[c & 15];
                } else {
                    out += char(c);
                }
        }
    }
    out += '"';
}

static void emit(const Node& nd, string& out) {
    switch (nd.type) {
        case 'o': {
            vector<size_t> idx(nd.keys.size());
            for (size_t i = 0; i < idx.size(); i++) idx[i] = i;
            sort(idx.begin(), idx.end(), [&](size_t a, size_t b) {
                return nd.keys[a] < nd.keys[b];
            });
            out += '{';
            for (size_t k = 0; k < idx.size(); k++) {
                if (k) out += ',';
                emitEscaped(nd.keys[idx[k]], out);
                out += ':';
                emit(nd.kids[idx[k]], out);
            }
            out += '}';
            break;
        }
        case 'a': {
            out += '[';
            for (size_t k = 0; k < nd.kids.size(); k++) {
                if (k) out += ',';
                emit(nd.kids[k], out);
            }
            out += ']';
            break;
        }
        case 's':
            emitEscaped(nd.str, out);
            break;
        case 'n':
            out += nd.str;
            break;
        case 't':
            out += "true";
            break;
        case 'f':
            out += "false";
            break;
        case 'z':
            out += "null";
            break;
    }
}

int main() {
    ios::sync_with_stdio(false);
    s.assign(istreambuf_iterator<char>(cin), istreambuf_iterator<char>());
    n = s.size();
    p = 0;
    Node root;
    try {
        skipws();
        root = parseValue();
        skipws();
        if (p != n) fail(p);
    } catch (const PErr& e) {
        printf("ERROR %zu\n", e.pos);
        return 0;
    }
    if (surrPos >= 0) {
        printf("SURROGATE %lld\n", surrPos);
        return 0;
    }
    if (dupPos >= 0) {
        string out = "DUPLICATE ";
        emitEscaped(dupKey, out);
        out += '\n';
        fwrite(out.data(), 1, out.size(), stdout);
        return 0;
    }
    string out;
    emit(root, out);
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```