```cpp
#include <bits/stdc++.h>
using namespace std;

static string s;
static size_t n;
static size_t p;
static const size_t NONE = SIZE_MAX;
static size_t minSurr = NONE;
static bool hasDup = false;
static size_t dupPos = 0;
static string dupKey;

struct SynErr { size_t off; };

[[noreturn]] static void fail(size_t o) { throw SynErr{o}; }

enum { OBJ, ARR, STR, NUM, TRUE_, FALSE_, NUL };

struct Val {
    int t = 0;
    string str;
    vector<Val> items;
    vector<string> keys;
};

static void ws() {
    while (p < n && (s[p] == ' ' || s[p] == '\t' || s[p] == '\n')) p++;
}

static int hexv(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static bool isDig(char c) { return c >= '0' && c <= '9'; }

static void utf8(unsigned cp, string& out) {
    if (cp < 0x80) {
        out += (char)cp;
    } else if (cp < 0x800) {
        out += (char)(0xC0 | (cp >> 6));
        out += (char)(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        out += (char)(0xE0 | (cp >> 12));
        out += (char)(0x80 | ((cp >> 6) & 0x3F));
        out += (char)(0x80 | (cp & 0x3F));
    } else {
        out += (char)(0xF0 | (cp >> 18));
        out += (char)(0x80 | ((cp >> 12) & 0x3F));
        out += (char)(0x80 | ((cp >> 6) & 0x3F));
        out += (char)(0x80 | (cp & 0x3F));
    }
}

static void expectLit(const char* lit) {
    for (; *lit; ++lit) {
        if (p >= n) fail(n);
        if (s[p] != *lit) fail(p);
        p++;
    }
}

// Assumes s[p] == '"'
static string parseString() {
    p++;
    string out;
    bool pend = false;
    size_t pendPos = 0;
    unsigned pendVal = 0;
    auto flush = [&]() {
        if (pend) {
            minSurr = min(minSurr, pendPos);
            pend = false;
        }
    };
    while (true) {
        if (p >= n) fail(n);
        unsigned char c = (unsigned char)s[p];
        if (c == '"') {
            flush();
            p++;
            return out;
        }
        if (c < 0x20) fail(p);
        if (c == '\\') {
            size_t esc = p;
            p++;
            if (p >= n) fail(n);
            char e = s[p];
            if (e == 'u') {
                p++;
                unsigned v = 0;
                for (int k = 0; k < 4; k++) {
                    if (p >= n) fail(n);
                    int h = hexv(s[p]);
                    if (h < 0) fail(p);
                    v = v * 16 + (unsigned)h;
                    p++;
                }
                if (pend && v >= 0xDC00 && v <= 0xDFFF) {
                    unsigned cp = 0x10000 + (pendVal - 0xD800) * 0x400 + (v - 0xDC00);
                    utf8(cp, out);
                    pend = false;
                } else {
                    flush();
                    if (v >= 0xD800 && v <= 0xDBFF) {
                        pend = true;
                        pendPos = esc;
                        pendVal = v;
                    } else {
                        if (v >= 0xDC00 && v <= 0xDFFF) minSurr = min(minSurr, esc);
                        utf8(v, out);
                    }
                }
                continue;
            }
            flush();
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                default: fail(p);
            }
            p++;
            continue;
        }
        flush();
        out += (char)c;
        p++;
    }
}

static Val parseValue() {
    if (p >= n) fail(n);
    char c = s[p];
    Val v;
    if (c == '{') {
        v.t = OBJ;
        p++;
        ws();
        if (p < n && s[p] == '}') { p++; return v; }
        set<string> seen;
        while (true) {
            if (p >= n) fail(n);
            if (s[p] != '"') fail(p);
            size_t kp = p;
            string key = parseString();
            ws();
            if (p >= n) fail(n);
            if (s[p] != ':') fail(p);
            p++;
            ws();
            Val item = parseValue();
            if (seen.count(key)) {
                if (!hasDup || kp < dupPos) {
                    hasDup = true;
                    dupPos = kp;
                    dupKey = key;
                }
            } else {
                seen.insert(key);
            }
            v.keys.push_back(key);
            v.items.push_back(std::move(item));
            ws();
            if (p >= n) fail(n);
            if (s[p] == ',') { p++; ws(); continue; }
            if (s[p] == '}') { p++; break; }
            fail(p);
        }
        return v;
    }
    if (c == '[') {
        v.t = ARR;
        p++;
        ws();
        if (p < n && s[p] == ']') { p++; return v; }
        while (true) {
            Val item = parseValue();
            v.items.push_back(std::move(item));
            ws();
            if (p >= n) fail(n);
            if (s[p] == ',') { p++; ws(); continue; }
            if (s[p] == ']') { p++; break; }
            fail(p);
        }
        return v;
    }
    if (c == '"') {
        v.t = STR;
        v.str = parseString();
        return v;
    }
    if (c == '-' || isDig(c)) {
        size_t st = p;
        if (s[p] == '-') p++;
        if (p >= n) fail(n);
        if (s[p] == '0') {
            p++;
        } else if (s[p] >= '1' && s[p] <= '9') {
            while (p < n && isDig(s[p])) p++;
        } else {
            fail(p);
        }
        if (p < n && s[p] == '.') {
            p++;
            if (p >= n) fail(n);
            if (!isDig(s[p])) fail(p);
            while (p < n && isDig(s[p])) p++;
        }
        if (p < n && (s[p] == 'e' || s[p] == 'E')) {
            p++;
            if (p < n && (s[p] == '+' || s[p] == '-')) p++;
            if (p >= n) fail(n);
            if (!isDig(s[p])) fail(p);
            while (p < n && isDig(s[p])) p++;
        }
        v.t = NUM;
        v.str = s.substr(st, p - st);
        return v;
    }
    if (c == 't') { expectLit("true"); v.t = TRUE_; return v; }
    if (c == 'f') { expectLit("false"); v.t = FALSE_; return v; }
    if (c == 'n') { expectLit("null"); v.t = NUL; return v; }
    fail(p);
}

static void writeStr(const string& str, string& out) {
    static const char* hx = "0123456789abcdef";
    out += '"';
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
                    out += hx[c >> 4];
                    out += hx[c & 15];
                } else {
                    out += (char)c;
                }
        }
    }
    out += '"';
}

static void writeCanon(const Val& v, string& out) {
    switch (v.t) {
        case OBJ: {
            vector<size_t> idx(v.items.size());
            for (size_t i = 0; i < idx.size(); i++) idx[i] = i;
            sort(idx.begin(), idx.end(), [&](size_t a, size_t b) {
                return v.keys[a] < v.keys[b];
            });
            out += '{';
            for (size_t k = 0; k < idx.size(); k++) {
                if (k) out += ',';
                size_t i = idx[k];
                writeStr(v.keys[i], out);
                out += ':';
                writeCanon(v.items[i], out);
            }
            out += '}';
            break;
        }
        case ARR: {
            out += '[';
            for (size_t i = 0; i < v.items.size(); i++) {
                if (i) out += ',';
                writeCanon(v.items[i], out);
            }
            out += ']';
            break;
        }
        case STR:
            writeStr(v.str, out);
            break;
        case NUM:
            out += v.str;
            break;
        case TRUE_:
            out += "true";
            break;
        case FALSE_:
            out += "false";
            break;
        case NUL:
            out += "null";
            break;
    }
}

int main() {
    ios::sync_with_stdio(false);
    s.assign(istreambuf_iterator<char>(cin), istreambuf_iterator<char>());
    n = s.size();
    p = 0;
    Val root;
    try {
        ws();
        root = parseValue();
        ws();
        if (p != n) fail(p);
    } catch (const SynErr& e) {
        cout << "ERROR " << e.off << "\n";
        return 0;
    }
    if (minSurr != NONE) {
        cout << "SURROGATE " << minSurr << "\n";
        return 0;
    }
    if (hasDup) {
        string out = "DUPLICATE ";
        writeStr(dupKey, out);
        cout << out << "\n";
        return 0;
    }
    string out;
    writeCanon(root, out);
    cout << out << "\n";
    return 0;
}
```