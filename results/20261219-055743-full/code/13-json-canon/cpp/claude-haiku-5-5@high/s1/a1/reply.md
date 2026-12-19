## Approach

The program parses the input once with a recursive-descent parser that builds each value's canonical text as it goes. Errors are reported by throwing with a byte offset, and the checks are applied in the required order.

- **Syntax:** Each parsing step fails at the first byte that cannot continue a valid text. Running out of input reports the input length. Keyword and number parsing follow the grammar exactly, so `01`, `[1.]`, `nulll` and similar cases give the expected offsets.
- **Surrogates:** A high-surrogate escape looks ahead for a low-surrogate escape. If one is found, the pair is decoded. Otherwise the escape is recorded as unpaired. Only the first unpaired backslash offset is kept. Because parsing runs in input order, that is the earliest one.
- **Duplicate keys:** Each key is checked against the keys already seen in its object immediately after it is parsed, before its value is parsed. This makes the first detected duplicate the one whose second occurrence starts earliest. Keys are stored as UTF-8 bytes, so byte equality is code-point equality.
- **Canonical output:** Objects sort their members by the UTF-8 bytes of the decoded key, which matches code-point order. Numbers are copied verbatim. Strings are re-escaped with lowercase `\u00xx` for other control characters.

Priority: a syntax error prints `ERROR`. Otherwise a surrogate error prints `SURROGATE`. Otherwise a duplicate prints `DUPLICATE`. Otherwise the canonical text is printed.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct SyntaxErr { size_t off; };

static string in;
static size_t n;
static size_t pos;
static bool haveSurr = false;
static size_t surrOff = 0;
static bool haveDup = false;
static string dupText;

static unsigned char cur() {
    if (pos >= n) throw SyntaxErr{n};
    return (unsigned char)in[pos];
}

static void skipWs() {
    while (pos < n && (in[pos] == ' ' || in[pos] == '\t' || in[pos] == '\n')) pos++;
}

static int hexVal(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static bool isDig(unsigned char c) { return c >= '0' && c <= '9'; }

static void appendUtf8(string& s, unsigned long cp) {
    if (cp < 0x80) {
        s += (char)cp;
    } else if (cp < 0x800) {
        s += (char)(0xC0 | (cp >> 6));
        s += (char)(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        s += (char)(0xE0 | (cp >> 12));
        s += (char)(0x80 | ((cp >> 6) & 0x3F));
        s += (char)(0x80 | (cp & 0x3F));
    } else {
        s += (char)(0xF0 | (cp >> 18));
        s += (char)(0x80 | ((cp >> 12) & 0x3F));
        s += (char)(0x80 | ((cp >> 6) & 0x3F));
        s += (char)(0x80 | (cp & 0x3F));
    }
}

static unsigned readHex4() {
    unsigned v = 0;
    for (int i = 0; i < 4; i++) {
        unsigned char c = cur();
        int h = hexVal(c);
        if (h < 0) throw SyntaxErr{pos};
        v = v * 16 + h;
        pos++;
    }
    return v;
}

// Lookahead for a low-surrogate escape at pos; consumes it on success.
static bool tryLow(unsigned& lo) {
    if (pos + 1 >= n || in[pos] != '\\' || in[pos + 1] != 'u') return false;
    if (pos + 6 > n) return false;
    unsigned v = 0;
    for (int i = 2; i < 6; i++) {
        int h = hexVal((unsigned char)in[pos + i]);
        if (h < 0) return false;
        v = v * 16 + h;
    }
    if (v < 0xDC00 || v > 0xDFFF) return false;
    lo = v;
    pos += 6;
    return true;
}

static void markSurr(size_t off) {
    if (!haveSurr) {
        haveSurr = true;
        surrOff = off;
    }
}

static string quoteCanon(const string& s) {
    string r = "\"";
    for (unsigned char c : s) {
        switch (c) {
            case '"': r += "\\\""; break;
            case '\\': r += "\\\\"; break;
            case 8: r += "\\b"; break;
            case 12: r += "\\f"; break;
            case 10: r += "\\n"; break;
            case 13: r += "\\r"; break;
            case 9: r += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[16];
                    snprintf(buf, sizeof buf, "\\u%04x", (unsigned)c);
                    r += buf;
                } else {
                    r += (char)c;
                }
        }
    }
    r += '"';
    return r;
}

static string parseString() {
    // cur() == '"'
    pos++;
    string out;
    while (true) {
        unsigned char c = cur();
        if (c == '"') { pos++; break; }
        if (c == '\\') {
            size_t bs = pos;
            pos++;
            unsigned char e = cur();
            switch (e) {
                case '"': out += '"'; pos++; break;
                case '\\': out += '\\'; pos++; break;
                case '/': out += '/'; pos++; break;
                case 'b': out += '\b'; pos++; break;
                case 'f': out += '\f'; pos++; break;
                case 'n': out += '\n'; pos++; break;
                case 'r': out += '\r'; pos++; break;
                case 't': out += '\t'; pos++; break;
                case 'u': {
                    pos++;
                    unsigned v = readHex4();
                    if (v >= 0xD800 && v <= 0xDBFF) {
                        unsigned lo;
                        if (tryLow(lo)) {
                            unsigned long cp = 0x10000UL + (unsigned long)(v - 0xD800) * 0x400UL + (lo - 0xDC00);
                            appendUtf8(out, cp);
                        } else {
                            markSurr(bs);
                        }
                    } else if (v >= 0xDC00 && v <= 0xDFFF) {
                        markSurr(bs);
                    } else {
                        appendUtf8(out, v);
                    }
                    break;
                }
                default:
                    throw SyntaxErr{pos};
            }
        } else if (c < 0x20) {
            throw SyntaxErr{pos};
        } else {
            out += (char)c;
            pos++;
        }
    }
    return out;
}

static string parseNumber() {
    size_t st = pos;
    if (cur() == '-') pos++;
    unsigned char c = cur();
    if (c == '0') {
        pos++;
    } else if (c >= '1' && c <= '9') {
        while (pos < n && isDig((unsigned char)in[pos])) pos++;
    } else {
        throw SyntaxErr{pos};
    }
    if (pos < n && in[pos] == '.') {
        pos++;
        c = cur();
        if (!isDig(c)) throw SyntaxErr{pos};
        while (pos < n && isDig((unsigned char)in[pos])) pos++;
    }
    if (pos < n && (in[pos] == 'e' || in[pos] == 'E')) {
        pos++;
        if (pos < n && (in[pos] == '+' || in[pos] == '-')) pos++;
        c = cur();
        if (!isDig(c)) throw SyntaxErr{pos};
        while (pos < n && isDig((unsigned char)in[pos])) pos++;
    }
    return in.substr(st, pos - st);
}

static void expectLit(const char* lit) {
    for (const char* p = lit; *p; p++) {
        unsigned char d = cur();
        if (d != (unsigned char)*p) throw SyntaxErr{pos};
        pos++;
    }
}

static string parseValue();

static string parseObject() {
    pos++;  // '{'
    skipWs();
    if (cur() == '}') { pos++; return "{}"; }
    vector<pair<string, string>> mem;
    set<string> seen;
    while (true) {
        if (cur() != '"') throw SyntaxErr{pos};
        string key = parseString();
        if (!seen.insert(key).second) {
            if (!haveDup) {
                haveDup = true;
                dupText = quoteCanon(key);
            }
        }
        skipWs();
        if (cur() != ':') throw SyntaxErr{pos};
        pos++;
        skipWs();
        string val = parseValue();
        skipWs();
        string item = quoteCanon(key) + ":" + val;
        mem.emplace_back(move(key), move(item));
        unsigned char c = cur();
        if (c == ',') {
            pos++;
            skipWs();
            continue;
        }
        if (c == '}') { pos++; break; }
        throw SyntaxErr{pos};
    }
    sort(mem.begin(), mem.end(), [](const pair<string, string>& a, const pair<string, string>& b) {
        return a.first < b.first;
    });
    string out = "{";
    for (size_t i = 0; i < mem.size(); i++) {
        if (i) out += ',';
        out += mem[i].second;
    }
    out += '}';
    return out;
}

static string parseArray() {
    pos++;  // '['
    skipWs();
    if (cur() == ']') { pos++; return "[]"; }
    string out = "[";
    bool first = true;
    while (true) {
        string v = parseValue();
        if (!first) out += ',';
        first = false;
        out += v;
        skipWs();
        unsigned char c = cur();
        if (c == ',') {
            pos++;
            skipWs();
            continue;
        }
        if (c == ']') { pos++; break; }
        throw SyntaxErr{pos};
    }
    out += ']';
    return out;
}

static string parseValue() {
    unsigned char c = cur();
    if (c == '{') return parseObject();
    if (c == '[') return parseArray();
    if (c == '"') return quoteCanon(parseString());
    if (c == '-' || isDig(c)) return parseNumber();
    if (c == 't') { expectLit("true"); return "true"; }
    if (c == 'f') { expectLit("false"); return "false"; }
    if (c == 'n') { expectLit("null"); return "null"; }
    throw SyntaxErr{pos};
}

int main() {
    in.assign(istreambuf_iterator<char>(cin), istreambuf_iterator<char>());
    n = in.size();
    pos = 0;
    try {
        skipWs();
        string res = parseValue();
        skipWs();
        if (pos < n) throw SyntaxErr{pos};
        if (haveSurr) {
            cout << "SURROGATE " << surrOff << "\n";
        } else if (haveDup) {
            cout << "DUPLICATE " << dupText << "\n";
        } else {
            cout << res << "\n";
        }
    } catch (SyntaxErr& e) {
        cout << "ERROR " << e.off << "\n";
    }
    return 0;
}
```