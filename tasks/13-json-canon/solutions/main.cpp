#include <algorithm>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <iterator>
#include <memory>
#include <string>
#include <unordered_set>
#include <utility>
#include <vector>

struct SyntaxError { size_t off; };

struct Node {
    enum Kind { OBJ, ARR, STR, NUM, LIT } kind;
    std::string text;  // decoded string / number text / literal
    std::vector<std::pair<std::string, std::unique_ptr<Node>>> members;
    std::vector<std::unique_ptr<Node>> elems;
};

static std::string in;
static size_t n, pos;
static size_t firstSurr = (size_t)-1;
static bool haveDup = false;
static std::string dupKey;

[[noreturn]] static void err(size_t o) { throw SyntaxError{o}; }
static void ws() { while (pos < n && (in[pos] == ' ' || in[pos] == '\t' || in[pos] == '\n')) pos++; }

static void putUtf8(std::string& s, unsigned cp) {
    if (cp < 0x80) s += (char)cp;
    else if (cp < 0x800) { s += (char)(0xC0 | (cp >> 6)); s += (char)(0x80 | (cp & 0x3F)); }
    else if (cp < 0x10000) { s += (char)(0xE0 | (cp >> 12)); s += (char)(0x80 | ((cp >> 6) & 0x3F)); s += (char)(0x80 | (cp & 0x3F)); }
    else { s += (char)(0xF0 | (cp >> 18)); s += (char)(0x80 | ((cp >> 12) & 0x3F)); s += (char)(0x80 | ((cp >> 6) & 0x3F)); s += (char)(0x80 | (cp & 0x3F)); }
}

static void unpaired(size_t o) { if (o < firstSurr) firstSurr = o; }

static std::string parseString() {
    // in[pos] == '"'
    pos++;
    std::string out;
    bool pend = false; unsigned pendV = 0; size_t pendOff = 0;
    auto flush = [&]() { if (pend) { unpaired(pendOff); putUtf8(out, pendV); pend = false; } };
    while (true) {
        if (pos >= n) err(n);
        unsigned char c = in[pos];
        if (c == '"') { pos++; break; }
        if (c < 0x20) err(pos);
        if (c == '\\') {
            size_t bs = pos;
            pos++;
            if (pos >= n) err(n);
            char e = in[pos];
            char simple = 0;
            switch (e) {
                case '"': simple = '"'; break;
                case '\\': simple = '\\'; break;
                case '/': simple = '/'; break;
                case 'b': simple = '\b'; break;
                case 'f': simple = '\f'; break;
                case 'n': simple = '\n'; break;
                case 'r': simple = '\r'; break;
                case 't': simple = '\t'; break;
                case 'u': break;
                default: err(pos);
            }
            if (e != 'u') { pos++; flush(); out += simple; continue; }
            pos++;
            unsigned v = 0;
            for (int i = 0; i < 4; i++) {
                if (pos >= n) err(n);
                char h = in[pos];
                int d = 0;
                if (h >= '0' && h <= '9') d = h - '0';
                else if (h >= 'a' && h <= 'f') d = h - 'a' + 10;
                else if (h >= 'A' && h <= 'F') d = h - 'A' + 10;
                else err(pos);
                v = v * 16 + d;
                pos++;
            }
            if (pend && v >= 0xDC00 && v <= 0xDFFF) {
                putUtf8(out, 0x10000 + (pendV - 0xD800) * 0x400 + (v - 0xDC00));
                pend = false;
                continue;
            }
            flush();
            if (v >= 0xD800 && v <= 0xDBFF) { pend = true; pendV = v; pendOff = bs; }
            else if (v >= 0xDC00 && v <= 0xDFFF) { unpaired(bs); putUtf8(out, v); }
            else putUtf8(out, v);
            continue;
        }
        flush();
        out += (char)c;
        pos++;
    }
    flush();
    return out;
}

static void parseNumber() {
    if (in[pos] == '-') pos++;
    if (pos >= n) err(n);
    if (in[pos] == '0') pos++;
    else if (in[pos] >= '1' && in[pos] <= '9') { while (pos < n && in[pos] >= '0' && in[pos] <= '9') pos++; }
    else err(pos);
    if (pos < n && in[pos] == '.') {
        pos++;
        if (pos >= n) err(n);
        if (!(in[pos] >= '0' && in[pos] <= '9')) err(pos);
        while (pos < n && in[pos] >= '0' && in[pos] <= '9') pos++;
    }
    if (pos < n && (in[pos] == 'e' || in[pos] == 'E')) {
        pos++;
        if (pos < n && (in[pos] == '+' || in[pos] == '-')) pos++;
        if (pos >= n) err(n);
        if (!(in[pos] >= '0' && in[pos] <= '9')) err(pos);
        while (pos < n && in[pos] >= '0' && in[pos] <= '9') pos++;
    }
}

static std::unique_ptr<Node> parseValue() {
    if (pos >= n) err(n);
    auto node = std::make_unique<Node>();
    char c = in[pos];
    if (c == '{') {
        node->kind = Node::OBJ;
        pos++;
        ws();
        if (pos >= n) err(n);
        if (in[pos] == '}') { pos++; return node; }
        std::unordered_set<std::string> seen;
        while (true) {
            if (pos >= n) err(n);
            if (in[pos] != '"') err(pos);
            std::string key = parseString();
            if (!seen.insert(key).second && !haveDup) { haveDup = true; dupKey = key; }
            ws();
            if (pos >= n) err(n);
            if (in[pos] != ':') err(pos);
            pos++;
            ws();
            auto v = parseValue();
            node->members.emplace_back(std::move(key), std::move(v));
            ws();
            if (pos >= n) err(n);
            if (in[pos] == ',') { pos++; ws(); continue; }
            if (in[pos] == '}') { pos++; return node; }
            err(pos);
        }
    } else if (c == '[') {
        node->kind = Node::ARR;
        pos++;
        ws();
        if (pos >= n) err(n);
        if (in[pos] == ']') { pos++; return node; }
        while (true) {
            node->elems.push_back(parseValue());
            ws();
            if (pos >= n) err(n);
            if (in[pos] == ',') { pos++; ws(); continue; }
            if (in[pos] == ']') { pos++; return node; }
            err(pos);
        }
    } else if (c == '"') {
        node->kind = Node::STR;
        node->text = parseString();
    } else if (c == '-' || (c >= '0' && c <= '9')) {
        node->kind = Node::NUM;
        size_t st = pos;
        parseNumber();
        node->text = in.substr(st, pos - st);
    } else if (c == 't' || c == 'f' || c == 'n') {
        const char* lit = c == 't' ? "true" : c == 'f' ? "false" : "null";
        size_t L = strlen(lit);
        for (size_t i = 0; i < L; i++) {
            if (pos >= n) err(n);
            if (in[pos] != lit[i]) err(pos);
            pos++;
        }
        node->kind = Node::LIT;
        node->text = lit;
    } else {
        err(pos);
    }
    return node;
}

static void writeStr(std::string& o, const std::string& s) {
    o += '"';
    static const char* hx = "0123456789abcdef";
    for (unsigned char c : s) {
        switch (c) {
            case '"': o += "\\\""; break;
            case '\\': o += "\\\\"; break;
            case '\b': o += "\\b"; break;
            case '\f': o += "\\f"; break;
            case '\n': o += "\\n"; break;
            case '\r': o += "\\r"; break;
            case '\t': o += "\\t"; break;
            default:
                if (c < 0x20) { o += "\\u00"; o += hx[c >> 4]; o += hx[c & 15]; }
                else o += (char)c;
        }
    }
    o += '"';
}

static bool byteLess(const std::string& a, const std::string& b) {
    size_t m = std::min(a.size(), b.size());
    int r = m ? memcmp(a.data(), b.data(), m) : 0;
    if (r != 0) return r < 0;
    return a.size() < b.size();
}

static void emit(std::string& o, Node* nd) {
    switch (nd->kind) {
        case Node::OBJ: {
            std::sort(nd->members.begin(), nd->members.end(),
                      [](const auto& x, const auto& y) { return byteLess(x.first, y.first); });
            o += '{';
            bool first = true;
            for (auto& m : nd->members) {
                if (!first) o += ',';
                first = false;
                writeStr(o, m.first);
                o += ':';
                emit(o, m.second.get());
            }
            o += '}';
            break;
        }
        case Node::ARR: {
            o += '[';
            for (size_t i = 0; i < nd->elems.size(); i++) {
                if (i) o += ',';
                emit(o, nd->elems[i].get());
            }
            o += ']';
            break;
        }
        case Node::STR: writeStr(o, nd->text); break;
        default: o += nd->text; break;
    }
}

int main() {
    std::ios::sync_with_stdio(false);
    in.assign(std::istreambuf_iterator<char>(std::cin), std::istreambuf_iterator<char>());
    n = in.size();
    pos = 0;
    std::unique_ptr<Node> root;
    try {
        ws();
        root = parseValue();
        ws();
        if (pos < n) err(pos);
    } catch (SyntaxError& e) {
        printf("ERROR %zu\n", e.off);
        return 0;
    }
    if (firstSurr != (size_t)-1) { printf("SURROGATE %zu\n", firstSurr); return 0; }
    if (haveDup) {
        std::string o;
        writeStr(o, dupKey);
        printf("DUPLICATE %s\n", o.c_str());
        return 0;
    }
    std::string o;
    emit(o, root.get());
    o += '\n';
    fwrite(o.data(), 1, o.size(), stdout);
    return 0;
}
