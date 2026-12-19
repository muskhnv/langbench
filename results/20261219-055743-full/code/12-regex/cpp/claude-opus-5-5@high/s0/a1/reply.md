The approach is to parse and validate each pattern, then build a Glushkov (position) automaton and simulate it on each subject with bitsets.

**Parsing and validation.** A recursive-descent parser follows the grammar directly. It throws on any rule violation:
- unbalanced parentheses;
- a quantifier with nothing to repeat;
- a malformed `{...}`, a bound above 100, or `m > n`;
- a stray `}` or `]`;
- a bad or trailing escape;
- an empty or unterminated class, or a reversed range.

Each class becomes a 128-bit character mask. A negated class is complemented, so it may end up empty and simply never match.

**Automaton construction.** Quantifiers are expanded straight into the position automaton rather than into a tree. For each subexpression the construction computes three things: whether it is nullable, its `first` set and its `last` set. The `follow` sets are updated when concatenating and when looping. Expansion follows the problem's rewriting, with some simplifications:
- `X{m}` and the mandatory part of `X{m,n}` become `m` fresh copies of `X`.
- The optional tail of `X{m,n}` is nested as `(X(X(X)?)?)?`.
- `X+` and `X{m,}` with `m ≥ 1` close a loop on the last copy instead of adding an extra copy.
- `X{0}` is never expanded at all.
- Concatenations are folded right to left, so each step only walks the `last` set of a single left piece.

This uses at most as many positions as the problem's size, which is at most 1000. Position 0 is the start state.

**Simulation.** The set of active positions is a `bitset<1024>`. For each subject character, take the union of the `follow` sets of all active positions, then AND it with the mask of positions that match that character. The subject matches if the final set contains an accepting position. The accepting positions are the root's `last` set, plus the start state when the pattern is nullable. Each step costs about `size × 16` machine words, so the work stays within the stated limits even for patterns like `(a*)*b` that blow up backtracking matchers.

```cpp
#include <bits/stdc++.h>
using namespace std;

typedef bitset<1024> BS;
typedef bitset<128> CS;

struct Node {
    int type; // 0 char,1 empty,2 cat,3 alt,4 rep
    CS mask;
    vector<int> ch;
    int m, n; // n=-1 inf
};

static vector<Node> nodes;
static string s;
static size_t pos_;
struct Bad {};

static const string ESC = "\\.[]()|*+?{}^-";

int newNode(int t) { nodes.push_back(Node()); nodes.back().type = t; return nodes.size() - 1; }

int parseRegex();

int readClassChar() {
    if (pos_ >= s.size()) throw Bad();
    char c = s[pos_];
    if (c == '\\') {
        if (pos_ + 1 >= s.size()) throw Bad();
        char d = s[pos_ + 1];
        if (ESC.find(d) == string::npos) throw Bad();
        pos_ += 2;
        return (unsigned char)d;
    }
    pos_++;
    return (unsigned char)c;
}

int parseClass() {
    // s[pos_]=='['
    pos_++;
    bool neg = false;
    if (pos_ < s.size() && s[pos_] == '^') { neg = true; pos_++; }
    CS m;
    int items = 0;
    while (true) {
        if (pos_ >= s.size()) throw Bad();
        if (s[pos_] == ']') { pos_++; break; }
        int x = readClassChar();
        if (pos_ < s.size() && s[pos_] == '-' && !(pos_ + 1 < s.size() && s[pos_ + 1] == ']')) {
            if (pos_ + 1 >= s.size()) throw Bad();
            pos_++;
            int y = readClassChar();
            if (x > y) throw Bad();
            for (int c = x; c <= y; c++) m[c] = 1;
        } else {
            m[x] = 1;
        }
        items++;
    }
    if (items == 0) throw Bad();
    if (neg) m.flip();
    int id = newNode(0);
    nodes[id].mask = m;
    return id;
}

int readNum() {
    size_t st = pos_;
    long long v = 0;
    while (pos_ < s.size() && isdigit((unsigned char)s[pos_])) {
        v = min(1000LL, v * 10 + (s[pos_] - '0'));
        pos_++;
    }
    if (pos_ == st) throw Bad();
    return (int)v;
}

int parseAtom() {
    char c = s[pos_];
    if (c == '(') {
        pos_++;
        int r = parseRegex();
        if (pos_ >= s.size() || s[pos_] != ')') throw Bad();
        pos_++;
        return r;
    }
    if (c == '*' || c == '+' || c == '?' || c == '{' || c == '}' || c == ']') throw Bad();
    if (c == '[') return parseClass();
    int id = newNode(0);
    if (c == '.') {
        nodes[id].mask.set();
        pos_++;
    } else if (c == '\\') {
        if (pos_ + 1 >= s.size()) throw Bad();
        char d = s[pos_ + 1];
        if (ESC.find(d) == string::npos) throw Bad();
        nodes[id].mask[(unsigned char)d] = 1;
        pos_ += 2;
    } else {
        nodes[id].mask[(unsigned char)c] = 1;
        pos_++;
    }
    return id;
}

int parsePiece() {
    int a = parseAtom();
    while (pos_ < s.size()) {
        char c = s[pos_];
        int m, n;
        if (c == '*') { m = 0; n = -1; pos_++; }
        else if (c == '+') { m = 1; n = -1; pos_++; }
        else if (c == '?') { m = 0; n = 1; pos_++; }
        else if (c == '{') {
            pos_++;
            m = readNum();
            if (pos_ >= s.size()) throw Bad();
            if (s[pos_] == '}') { n = m; pos_++; }
            else if (s[pos_] == ',') {
                pos_++;
                if (pos_ >= s.size()) throw Bad();
                if (s[pos_] == '}') { n = -1; pos_++; }
                else {
                    n = readNum();
                    if (pos_ >= s.size() || s[pos_] != '}') throw Bad();
                    pos_++;
                }
            } else throw Bad();
            if (m > 100 || n > 100) throw Bad();
            if (n != -1 && m > n) throw Bad();
        } else break;
        int r = newNode(4);
        nodes[r].ch.push_back(a);
        nodes[r].m = m; nodes[r].n = n;
        a = r;
    }
    return a;
}

int parseBranch() {
    int id = newNode(2);
    vector<int> ch;
    while (pos_ < s.size() && s[pos_] != '|' && s[pos_] != ')') {
        ch.push_back(parsePiece());
    }
    nodes[id].ch = ch;
    return id;
}

int parseRegex() {
    int id = newNode(3);
    vector<int> ch;
    ch.push_back(parseBranch());
    while (pos_ < s.size() && s[pos_] == '|') {
        pos_++;
        ch.push_back(parseBranch());
    }
    nodes[id].ch = ch;
    return id;
}

struct Info {
    bool nul;
    BS first, last;
};

static BS follow_[1024];
static BS cmask[128];
static int npos;

Info emptyInfo() { Info r; r.nul = true; return r; }

Info cat(const Info &a, const Info &b) {
    for (size_t p = a.last._Find_first(); p < 1024; p = a.last._Find_next(p)) follow_[p] |= b.first;
    Info r;
    r.first = a.first;
    if (a.nul) r.first |= b.first;
    r.last = b.last;
    if (b.nul) r.last |= a.last;
    r.nul = a.nul && b.nul;
    return r;
}

void loop(Info &x) {
    for (size_t p = x.last._Find_first(); p < 1024; p = x.last._Find_next(p)) follow_[p] |= x.first;
}

Info expand(int id) {
    Node &nd = nodes[id];
    if (nd.type == 0) {
        int p = ++npos;
        follow_[p].reset();
        for (int c = 0; c < 128; c++) if (nd.mask[c]) cmask[c][p] = 1;
        Info r; r.nul = false; r.first[p] = 1; r.last[p] = 1;
        return r;
    }
    if (nd.type == 1) return emptyInfo();
    if (nd.type == 2) {
        vector<int> ch = nd.ch;
        if (ch.empty()) return emptyInfo();
        Info r = expand(ch.back());
        for (int i = (int)ch.size() - 2; i >= 0; i--) {
            Info x = expand(ch[i]);
            r = cat(x, r);
        }
        return r;
    }
    if (nd.type == 3) {
        vector<int> ch = nd.ch;
        Info r = expand(ch[0]);
        for (size_t i = 1; i < ch.size(); i++) {
            Info x = expand(ch[i]);
            r.nul = r.nul || x.nul;
            r.first |= x.first;
            r.last |= x.last;
        }
        return r;
    }
    // rep
    int child = nd.ch[0], m = nd.m, n = nd.n;
    if (n == 0) return emptyInfo();
    if (n == -1) {
        if (m == 0) {
            Info x = expand(child);
            loop(x);
            x.nul = true;
            return x;
        }
        Info r = expand(child);
        loop(r);
        for (int i = 0; i < m - 1; i++) {
            Info x = expand(child);
            r = cat(x, r);
        }
        return r;
    }
    int k = n - m;
    bool have = false;
    Info r;
    if (k > 0) {
        Info tail = expand(child);
        tail.nul = true;
        for (int j = 1; j < k; j++) {
            Info x = expand(child);
            x = cat(x, tail);
            x.nul = true;
            tail = x;
        }
        r = tail; have = true;
    }
    for (int i = 0; i < m; i++) {
        Info x = expand(child);
        if (have) r = cat(x, r);
        else { r = x; have = true; }
    }
    return r;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line;
    string out;
    auto gl = [&](string &l) -> bool {
        if (!getline(cin, l)) return false;
        if (!l.empty() && l.back() == '\r') l.pop_back();
        return true;
    };
    while (gl(line)) {
        string pat = line;
        string kl;
        if (!gl(kl)) break;
        int k = atoi(kl.c_str());
        vector<string> subs(k);
        for (int i = 0; i < k; i++) gl(subs[i]);
        nodes.clear();
        s = pat; pos_ = 0;
        int root = -1;
        bool bad = false;
        try {
            root = parseRegex();
            if (pos_ != s.size()) throw Bad();
        } catch (Bad &) { bad = true; }
        if (bad) { out += "INVALID\n"; continue; }
        npos = 0;
        for (int c = 0; c < 128; c++) cmask[c].reset();
        follow_[0].reset();
        Info r = expand(root);
        follow_[0] = r.first;
        BS fin = r.last;
        if (r.nul) fin[0] = 1;
        for (int i = 0; i < k; i++) {
            const string &t = subs[i];
            BS cur; cur[0] = 1;
            for (char ch : t) {
                BS nx;
                for (size_t p = cur._Find_first(); p < 1024; p = cur._Find_next(p)) nx |= follow_[p];
                nx &= cmask[(unsigned char)ch & 127];
                cur = nx;
                if (cur.none()) break;
            }
            out += (cur & fin).any() ? "YES\n" : "NO\n";
        }
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```