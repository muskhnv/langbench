**Approach.** A single left-to-right recursive-descent pass over the bytes does all four checks.

1. **Syntax.**
   - The grammar is LL(1), so the first byte that the parser cannot accept is exactly the first byte that cannot continue any valid JSON text. Its offset is the error offset.
   - If the input ends while a value is still incomplete, the offset is the input length.
   - Every check reads the current byte and throws that offset. Examples are a digit after a leading `0`, a non-digit after `.` or `e`, a wrong keyword letter, a raw control byte in a string, or a bad escape.
2. **Surrogates.**
   - While decoding a string, a pending high-surrogate escape is remembered together with the offset of its backslash.
   - The next item in the string decides its fate. A `\u` low-surrogate escape forms a pair; anything else (another escape, a raw byte, or the closing quote) makes the pending high surrogate unpaired.
   - A low surrogate that does not complete a pair is unpaired.
   - Offsets are recorded in input order, so the smallest recorded offset is the first unpaired escape.
3. **Duplicates.**
   - Each object stores its members in a `std::map` keyed by the decoded UTF-8 byte string.
   - Keys are detected in input order, so the first collision found is the one whose second occurrence starts earliest.
4. **Canonical form.**
   - `std::map` orders keys by byte comparison, which for UTF-8 equals code-point order.
   - Numbers keep their raw text.
   - Strings are re-escaped with exactly the required escapes: `\"`, `\\`, `\b`, `\f`, `\n`, `\r`, `\t`, and `\u00xx` in lowercase for other control characters. Everything else is written raw.

All three error checks are reported only after the whole input has parsed successfully, so a later syntax error always wins.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Node {
    int type; // 0 obj,1 arr,2 str,3 num,4 lit
    string s;
    vector<int> elems;
    map<string,int> obj;
};

static string in;
static size_t n, p;
static vector<Node> nodes;
static long long firstSur = -1;
static long long dupOff = -1;
static string dupKey;

struct Err { size_t off; };

static void fail(size_t o) { throw Err{o}; }
static void ws() { while (p < n && (in[p] == ' ' || in[p] == '\t' || in[p] == '\n')) p++; }
static void recSur(size_t o) { if (firstSur < 0 || (long long)o < firstSur) firstSur = o; }

static void emitCP(string &out, unsigned cp) {
    if (cp < 0x80) out += (char)cp;
    else if (cp < 0x800) { out += (char)(0xC0 | (cp >> 6)); out += (char)(0x80 | (cp & 63)); }
    else if (cp < 0x10000) { out += (char)(0xE0 | (cp >> 12)); out += (char)(0x80 | ((cp >> 6) & 63)); out += (char)(0x80 | (cp & 63)); }
    else { out += (char)(0xF0 | (cp >> 18)); out += (char)(0x80 | ((cp >> 12) & 63)); out += (char)(0x80 | ((cp >> 6) & 63)); out += (char)(0x80 | (cp & 63)); }
}

static int hexv(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static string parseString() {
    // at '"'
    p++;
    string out;
    bool pending = false; size_t pendOff = 0; unsigned pendVal = 0;
    while (true) {
        if (p >= n) fail(n);
        unsigned char c = in[p];
        if (c == '"') {
            p++;
            if (pending) { recSur(pendOff); pending = false; }
            break;
        }
        if (c < 0x20) fail(p);
        if (c == '\\') {
            size_t bs = p;
            p++;
            if (p >= n) fail(n);
            char e = in[p];
            bool isU = false; unsigned v = 0;
            switch (e) {
                case '"': v = '"'; break;
                case '\\': v = '\\'; break;
                case '/': v = '/'; break;
                case 'b': v = 8; break;
                case 'f': v = 12; break;
                case 'n': v = 10; break;
                case 'r': v = 13; break;
                case 't': v = 9; break;
                case 'u': isU = true; break;
                default: fail(p);
            }
            p++;
            if (isU) {
                for (int i = 0; i < 4; i++) {
                    if (p >= n) fail(n);
                    int h = hexv(in[p]);
                    if (h < 0) fail(p);
                    v = v * 16 + h;
                    p++;
                }
            }
            if (pending) {
                if (isU && v >= 0xDC00 && v <= 0xDFFF) {
                    unsigned cp = 0x10000 + (pendVal - 0xD800) * 0x400 + (v - 0xDC00);
                    emitCP(out, cp);
                    pending = false;
                    continue;
                }
                recSur(pendOff);
                pending = false;
            }
            if (isU && v >= 0xD800 && v <= 0xDBFF) {
                pending = true; pendOff = bs; pendVal = v;
            } else if (isU && v >= 0xDC00 && v <= 0xDFFF) {
                recSur(bs);
                emitCP(out, v);
            } else {
                emitCP(out, v);
            }
        } else {
            if (pending) { recSur(pendOff); pending = false; }
            out += (char)c;
            p++;
        }
    }
    return out;
}

static int parseValue();

static int newNode(int t) { nodes.push_back(Node()); nodes.back().type = t; return (int)nodes.size() - 1; }

static void keyword(const char *w) {
    for (int i = 0; w[i]; i++) {
        if (p >= n) fail(n);
        if (in[p] != w[i]) fail(p);
        p++;
    }
}

static int parseValue() {
    if (p >= n) fail(n);
    char c = in[p];
    if (c == '{') {
        int id = newNode(0);
        p++; ws();
        if (p >= n) fail(n);
        if (in[p] == '}') { p++; return id; }
        while (true) {
            if (p >= n) fail(n);
            if (in[p] != '"') fail(p);
            size_t ks = p;
            string key = parseString();
            ws();
            if (p >= n) fail(n);
            if (in[p] != ':') fail(p);
            p++; ws();
            int v = parseValue();
            auto it = nodes[id].obj.find(key);
            if (it != nodes[id].obj.end()) {
                if (dupOff < 0 || (long long)ks < dupOff) { dupOff = ks; dupKey = key; }
            } else nodes[id].obj.emplace(key, v);
            ws();
            if (p >= n) fail(n);
            if (in[p] == ',') { p++; ws(); continue; }
            if (in[p] == '}') { p++; break; }
            fail(p);
        }
        return id;
    } else if (c == '[') {
        int id = newNode(1);
        p++; ws();
        if (p >= n) fail(n);
        if (in[p] == ']') { p++; return id; }
        while (true) {
            int v = parseValue();
            nodes[id].elems.push_back(v);
            ws();
            if (p >= n) fail(n);
            if (in[p] == ',') { p++; ws(); continue; }
            if (in[p] == ']') { p++; break; }
            fail(p);
        }
        return id;
    } else if (c == '"') {
        string s = parseString();
        int id = newNode(2);
        nodes[id].s = move(s);
        return id;
    } else if (c == '-' || (c >= '0' && c <= '9')) {
        size_t st = p;
        if (in[p] == '-') { p++; }
        if (p >= n) fail(n);
        if (in[p] == '0') p++;
        else if (in[p] >= '1' && in[p] <= '9') { while (p < n && isdigit((unsigned char)in[p])) p++; }
        else fail(p);
        if (p < n && in[p] == '.') {
            p++;
            if (p >= n) fail(n);
            if (!isdigit((unsigned char)in[p])) fail(p);
            while (p < n && isdigit((unsigned char)in[p])) p++;
        }
        if (p < n && (in[p] == 'e' || in[p] == 'E')) {
            p++;
            if (p >= n) fail(n);
            if (in[p] == '+' || in[p] == '-') p++;
            if (p >= n) fail(n);
            if (!isdigit((unsigned char)in[p])) fail(p);
            while (p < n && isdigit((unsigned char)in[p])) p++;
        }
        int id = newNode(3);
        nodes[id].s = in.substr(st, p - st);
        return id;
    } else if (c == 't') {
        keyword("true"); int id = newNode(4); nodes[id].s = "true"; return id;
    } else if (c == 'f') {
        keyword("false"); int id = newNode(4); nodes[id].s = "false"; return id;
    } else if (c == 'n') {
        keyword("null"); int id = newNode(4); nodes[id].s = "null"; return id;
    }
    fail(p);
    return -1;
}

static void writeStr(string &out, const string &s) {
    out += '"';
    static const char *hx = "0123456789abcdef";
    for (unsigned char b : s) {
        switch (b) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case 8: out += "\\b"; break;
            case 12: out += "\\f"; break;
            case 10: out += "\\n"; break;
            case 13: out += "\\r"; break;
            case 9: out += "\\t"; break;
            default:
                if (b < 0x20) { out += "\\u00"; out += hx[b >> 4]; out += hx[b & 15]; }
                else out += (char)b;
        }
    }
    out += '"';
}

static void writeNode(string &out, int id) {
    Node &nd = nodes[id];
    if (nd.type == 0) {
        out += '{';
        bool first = true;
        for (auto &kv : nd.obj) {
            if (!first) out += ',';
            first = false;
            writeStr(out, kv.first);
            out += ':';
            writeNode(out, kv.second);
        }
        out += '}';
    } else if (nd.type == 1) {
        out += '[';
        for (size_t i = 0; i < nd.elems.size(); i++) {
            if (i) out += ',';
            writeNode(out, nd.elems[i]);
        }
        out += ']';
    } else if (nd.type == 2) {
        writeStr(out, nd.s);
    } else {
        out += nd.s;
    }
}

int main() {
    ios::sync_with_stdio(false);
    in.assign(istreambuf_iterator<char>(cin), istreambuf_iterator<char>());
    n = in.size(); p = 0;
    int root = -1;
    try {
        ws();
        root = parseValue();
        ws();
        if (p < n) fail(p);
    } catch (Err &e) {
        printf("ERROR %zu\n", e.off);
        return 0;
    }
    if (firstSur >= 0) { printf("SURROGATE %lld\n", firstSur); return 0; }
    if (dupOff >= 0) {
        string o = "DUPLICATE ";
        writeStr(o, dupKey);
        o += '\n';
        fwrite(o.data(), 1, o.size(), stdout);
        return 0;
    }
    string out;
    writeNode(out, root);
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```