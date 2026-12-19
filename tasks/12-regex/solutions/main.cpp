// Whole-string regex matcher: recursive-descent parser -> AST -> Glushkov
// position automaton (counted repetitions expanded) -> bit-parallel NFA simulation.
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>
#include <algorithm>
using namespace std;

typedef uint64_t u64;
static const int INF = -1;

enum { EMPTY = 0, CS = 1, CAT = 2, ALT = 3, REP = 4 };

struct Node {
    int type = EMPTY;
    u64 cs[2] = {0, 0};
    vector<int> kids;
    int m = 0, n = 0;
};

static vector<Node> nodes;

static int newNode(int type) {
    nodes.emplace_back();
    nodes.back().type = type;
    return (int)nodes.size() - 1;
}

static int mkEmpty() { return newNode(EMPTY); }

static int mkCS(u64 lo, u64 hi) {
    int id = newNode(CS);
    nodes[id].cs[0] = lo;
    nodes[id].cs[1] = hi;
    return id;
}

static int mkRep(int x, int m, int n) {
    if (nodes[x].type == EMPTY) return x;  // epsilon repeated is epsilon
    if (n == 0) return mkEmpty();
    if (m == 1 && n == 1) return x;
    auto kind = [](int a, int b) -> int {  // 1 = *, 2 = +, 3 = ?, 0 = other
        if (a == 0 && b == INF) return 1;
        if (a == 1 && b == INF) return 2;
        if (a == 0 && b == 1) return 3;
        return 0;
    };
    if (nodes[x].type == REP) {
        int ik = kind(nodes[x].m, nodes[x].n);
        int ok = kind(m, n);
        if (ik == 1) return x;  // (X*){m,n} with n >= 1 is X*
        if (ik && ok) {
            int y = nodes[x].kids[0];
            int r;
            if (ok == 1 || ik != ok) r = 1;  // star
            else r = ok;                       // ++ -> +, ?? -> ?
            int id = newNode(REP);
            nodes[id].kids.push_back(y);
            if (r == 1) { nodes[id].m = 0; nodes[id].n = INF; }
            else if (r == 2) { nodes[id].m = 1; nodes[id].n = INF; }
            else { nodes[id].m = 0; nodes[id].n = 1; }
            return id;
        }
    }
    int id = newNode(REP);
    nodes[id].kids.push_back(x);
    nodes[id].m = m;
    nodes[id].n = n;
    return id;
}

static int mkCat(const vector<int>& ps) {
    vector<int> k;
    for (int c : ps) {
        if (nodes[c].type == EMPTY) continue;
        if (nodes[c].type == CAT) for (int g : nodes[c].kids) k.push_back(g);
        else k.push_back(c);
    }
    if (k.empty()) return mkEmpty();
    if (k.size() == 1) return k[0];
    int id = newNode(CAT);
    nodes[id].kids = k;
    return id;
}

static int mkAlt(const vector<int>& bs) {
    vector<int> k;
    bool hasEmpty = false;
    for (int c : bs) {
        if (nodes[c].type == EMPTY) { hasEmpty = true; continue; }
        if (nodes[c].type == ALT) for (int g : nodes[c].kids) k.push_back(g);
        else k.push_back(c);
    }
    if (k.empty()) return mkEmpty();
    int r;
    if (k.size() == 1) r = k[0];
    else {
        r = newNode(ALT);
        nodes[r].kids = k;
    }
    if (hasEmpty) r = mkRep(r, 0, 1);
    return r;
}

static bool isEscapable(char c) {
    switch (c) {
        case '\\': case '.': case '[': case ']': case '(': case ')': case '|':
        case '*': case '+': case '?': case '{': case '}': case '^': case '-':
            return true;
    }
    return false;
}

static bool isSpecial(char c) {
    switch (c) {
        case '\\': case '.': case '[': case ']': case '(': case ')': case '|':
        case '*': case '+': case '?': case '{': case '}':
            return true;
    }
    return false;
}

struct Parser {
    const string& s;
    size_t i = 0;
    bool bad = false;
    explicit Parser(const string& str) : s(str) {}

    bool at(char c) const { return i < s.size() && s[i] == c; }

    int parseRegex() {
        vector<int> br;
        br.push_back(parseBranch());
        while (!bad && at('|')) {
            i++;
            br.push_back(parseBranch());
        }
        if (bad) return 0;
        return mkAlt(br);
    }

    int parseBranch() {
        vector<int> ps;
        while (!bad && i < s.size() && s[i] != '|' && s[i] != ')') ps.push_back(parsePiece());
        if (bad) return 0;
        return mkCat(ps);
    }

    // reads digits; returns false if none. value capped.
    bool readNum(int& v) {
        size_t st = i;
        long long x = 0;
        while (i < s.size() && s[i] >= '0' && s[i] <= '9') {
            x = x * 10 + (s[i] - '0');
            if (x > 1000) x = 1000;
            i++;
        }
        v = (int)x;
        return i > st;
    }

    int parsePiece() {
        int a = parseAtom();
        if (bad) return 0;
        while (i < s.size()) {
            char c = s[i];
            if (c == '*') { i++; a = mkRep(a, 0, INF); }
            else if (c == '+') { i++; a = mkRep(a, 1, INF); }
            else if (c == '?') { i++; a = mkRep(a, 0, 1); }
            else if (c == '{') {
                i++;
                int m, n;
                if (!readNum(m)) { bad = true; return 0; }
                if (at('}')) { i++; n = m; }
                else if (at(',')) {
                    i++;
                    if (at('}')) { i++; n = INF; }
                    else {
                        if (!readNum(n)) { bad = true; return 0; }
                        if (!at('}')) { bad = true; return 0; }
                        i++;
                    }
                } else { bad = true; return 0; }
                if (m > 100 || (n != INF && n > 100) || (n != INF && m > n)) { bad = true; return 0; }
                a = mkRep(a, m, n);
            } else break;
        }
        return a;
    }

    // reads one class character; returns -1 on error.
    int classChar() {
        if (i >= s.size()) return -1;
        char c = s[i];
        if (c == '\\') {
            if (i + 1 >= s.size() || !isEscapable(s[i + 1])) return -1;
            i += 2;
            return (unsigned char)s[i - 1];
        }
        i++;
        return (unsigned char)c;
    }

    int parseClass() {
        // s[i] == '['
        i++;
        bool neg = false;
        if (at('^')) { neg = true; i++; }
        u64 b[2] = {0, 0};
        int items = 0;
        while (true) {
            if (i >= s.size()) { bad = true; return 0; }
            if (s[i] == ']') { i++; break; }
            int x = classChar();
            if (x < 0) { bad = true; return 0; }
            int y = x;
            if (at('-') && i + 1 < s.size() && s[i + 1] != ']') {
                i++;
                y = classChar();
                if (y < 0) { bad = true; return 0; }
                if (y < x) { bad = true; return 0; }
            } else if (at('-') && i + 1 >= s.size()) {
                // '-' is the last char of the pattern: unterminated class either way
                bad = true;
                return 0;
            }
            for (int c = x; c <= y; c++) b[c >> 6] |= 1ULL << (c & 63);
            items++;
        }
        if (items == 0) { bad = true; return 0; }
        if (neg) { b[0] = ~b[0]; b[1] = ~b[1]; }
        return mkCS(b[0], b[1]);
    }

    int parseAtom() {
        char c = s[i];
        if (c == '(') {
            i++;
            int r = parseRegex();
            if (bad) return 0;
            if (!at(')')) { bad = true; return 0; }
            i++;
            return r;
        }
        if (c == '.') { i++; return mkCS(~0ULL, ~0ULL); }
        if (c == '\\') {
            if (i + 1 >= s.size() || !isEscapable(s[i + 1])) { bad = true; return 0; }
            unsigned char e = (unsigned char)s[i + 1];
            i += 2;
            u64 b[2] = {0, 0};
            b[e >> 6] |= 1ULL << (e & 63);
            return mkCS(b[0], b[1]);
        }
        if (c == '[') return parseClass();
        if (isSpecial(c)) { bad = true; return 0; }
        i++;
        unsigned char e = (unsigned char)c;
        u64 b[2] = {0, 0};
        b[e >> 6] |= 1ULL << (e & 63);
        return mkCS(b[0], b[1]);
    }
};

// ---------- Glushkov construction ----------
static int W;                      // words per bitset
static vector<u64> follow;         // npos * W
static vector<int> posChar;        // node id of the CS for each position
static int npos;

static long long countPos(int x) {
    const Node& nd = nodes[x];
    switch (nd.type) {
        case EMPTY: return 0;
        case CS: return 1;
        case CAT: case ALT: {
            long long s = 0;
            for (int k : nd.kids) s = min(s + countPos(k), 1000000000LL);
            return s;
        }
        case REP: {
            long long c = countPos(nd.kids[0]);
            long long mult = nd.n == INF ? max(nd.m, 1) : nd.n;
            return min(c * mult, 1000000000LL);
        }
    }
    return 0;
}

static bool nullableOf(int x) {
    const Node& nd = nodes[x];
    switch (nd.type) {
        case EMPTY: return true;
        case CS: return false;
        case CAT:
            for (int k : nd.kids) if (!nullableOf(k)) return false;
            return true;
        case ALT:
            for (int k : nd.kids) if (nullableOf(k)) return true;
            return false;
        case REP: return nd.m == 0 || nullableOf(nd.kids[0]);
    }
    return true;
}

struct Info {
    bool nullable = true;
    vector<u64> first, last;
    int lo = 0, hi = 0;  // position range [lo, hi)
    Info() : first(W, 0), last(W, 0) {}
};

static void addEdges(const vector<u64>& L, int llo, int lhi, const vector<u64>& F, int flo, int fhi) {
    if (llo >= lhi || flo >= fhi) return;
    int fw0 = flo >> 6, fw1 = (fhi - 1) >> 6;
    for (int w = llo >> 6; w <= ((lhi - 1) >> 6); w++) {
        u64 bits = L[w];
        while (bits) {
            int p = w * 64 + __builtin_ctzll(bits);
            bits &= bits - 1;
            u64* row = &follow[(size_t)p * W];
            for (int k = fw0; k <= fw1; k++) row[k] |= F[k];
        }
    }
}

static Info build(int x);

struct Acc {
    Info r;
    bool any = false;
    void add(Info&& in) {
        if (!any) {
            r = std::move(in);
            any = true;
            return;
        }
        addEdges(r.last, r.lo, r.hi, in.first, in.lo, in.hi);
        if (r.nullable)
            for (int w = 0; w < W; w++) r.first[w] |= in.first[w];
        if (in.nullable)
            for (int w = 0; w < W; w++) in.last[w] |= r.last[w];
        r.last.swap(in.last);
        r.nullable = r.nullable && in.nullable;
        if (in.lo < in.hi) {
            if (r.lo >= r.hi) { r.lo = in.lo; r.hi = in.hi; }
            else { r.lo = min(r.lo, in.lo); r.hi = max(r.hi, in.hi); }
        }
    }
    Info take() {
        if (!any) return Info();
        return std::move(r);
    }
};

static Info build(int x) {
    const Node& nd = nodes[x];
    switch (nd.type) {
        case EMPTY: return Info();
        case CS: {
            Info r;
            int p = npos++;
            posChar.push_back(x);
            r.nullable = false;
            r.first[p >> 6] |= 1ULL << (p & 63);
            r.last[p >> 6] |= 1ULL << (p & 63);
            r.lo = p;
            r.hi = p + 1;
            return r;
        }
        case CAT: {
            Acc acc;
            for (int k : nd.kids) acc.add(build(k));
            return acc.take();
        }
        case ALT: {
            Info r;
            r.nullable = false;
            bool started = false;
            for (int k : nd.kids) {
                Info c = build(k);
                for (int w = 0; w < W; w++) { r.first[w] |= c.first[w]; r.last[w] |= c.last[w]; }
                r.nullable = r.nullable || c.nullable;
                if (c.lo < c.hi) {
                    if (!started) { r.lo = c.lo; r.hi = c.hi; started = true; }
                    else { r.lo = min(r.lo, c.lo); r.hi = max(r.hi, c.hi); }
                }
            }
            return r;
        }
        case REP: {
            int child = nd.kids[0];
            int m = nd.m, n = nd.n;
            if (n == INF) {
                Acc acc;
                for (int t = 0; t + 1 < m; t++) acc.add(build(child));
                Info c = build(child);
                addEdges(c.last, c.lo, c.hi, c.first, c.lo, c.hi);
                if (m == 0) c.nullable = true;
                acc.add(std::move(c));
                return acc.take();
            } else {
                Acc acc;
                for (int t = 0; t < m; t++) acc.add(build(child));
                for (int t = m; t < n; t++) {
                    Info c = build(child);
                    c.nullable = true;
                    acc.add(std::move(c));
                }
                return acc.take();
            }
        }
    }
    return Info();
}

int main() {
    // read all input
    string data;
    {
        static char buf[1 << 16];
        size_t r;
        while ((r = fread(buf, 1, sizeof buf, stdin)) > 0) data.append(buf, r);
    }
    vector<pair<size_t, size_t>> lines;  // start, length
    {
        size_t st = 0;
        for (size_t i = 0; i < data.size(); i++) {
            if (data[i] == '\n') {
                size_t len = i - st;
                if (len > 0 && data[i - 1] == '\r') len--;
                lines.push_back({st, len});
                st = i + 1;
            }
        }
        if (st < data.size()) lines.push_back({st, data.size() - st});
    }
    auto lineStr = [&](size_t idx) { return string(data, lines[idx].first, lines[idx].second); };

    string out;
    size_t li = 0;
    while (li < lines.size()) {
        string pat = lineStr(li++);
        if (li >= lines.size()) break;
        long long k = 0;
        {
            string ks = lineStr(li++);
            for (char c : ks) if (c >= '0' && c <= '9') k = k * 10 + (c - '0');
        }
        size_t subStart = li;
        li += (size_t)k;
        if (li > lines.size()) li = lines.size();
        size_t subEnd = li;

        nodes.clear();
        Parser P(pat);
        int root = P.parseRegex();
        if (!P.bad && P.i != pat.size()) P.bad = true;
        if (P.bad) {
            out += "INVALID\n";
            continue;
        }
        if (subEnd == subStart) continue;

        bool rootNullable = nullableOf(root);
        bool needBuild = false;
        for (size_t j = subStart; j < subEnd; j++)
            if (lines[j].second > 0) { needBuild = true; break; }
        if (!needBuild) {
            for (size_t j = subStart; j < subEnd; j++) out += rootNullable ? "YES\n" : "NO\n";
            continue;
        }

        long long cnt = countPos(root);
        if (cnt < 1) cnt = 1;
        W = (int)((cnt + 63) / 64);
        npos = 0;
        posChar.clear();
        follow.assign((size_t)cnt * W, 0);
        Info top = build(root);
        // per-character masks
        vector<u64> mask((size_t)128 * W, 0);
        for (int p = 0; p < npos; p++) {
            const Node& nd = nodes[posChar[p]];
            for (int c = 0; c < 128; c++)
                if ((nd.cs[c >> 6] >> (c & 63)) & 1) mask[(size_t)c * W + (p >> 6)] |= 1ULL << (p & 63);
        }
        vector<u64> S(W), T(W);
        for (size_t j = subStart; j < subEnd; j++) {
            const char* sp = data.data() + lines[j].first;
            size_t len = lines[j].second;
            bool ok;
            if (len == 0) ok = top.nullable;
            else {
                bool alive = false;
                {
                    unsigned c = (unsigned char)sp[0] & 127;
                    const u64* mk = &mask[(size_t)c * W];
                    u64 orv = 0;
                    for (int w = 0; w < W; w++) { S[w] = top.first[w] & mk[w]; orv |= S[w]; }
                    alive = orv != 0;
                }
                for (size_t t = 1; t < len && alive; t++) {
                    fill(T.begin(), T.end(), 0);
                    for (int w = 0; w < W; w++) {
                        u64 bits = S[w];
                        while (bits) {
                            int p = w * 64 + __builtin_ctzll(bits);
                            bits &= bits - 1;
                            const u64* row = &follow[(size_t)p * W];
                            for (int q = 0; q < W; q++) T[q] |= row[q];
                        }
                    }
                    unsigned c = (unsigned char)sp[t] & 127;
                    const u64* mk = &mask[(size_t)c * W];
                    u64 orv = 0;
                    for (int w = 0; w < W; w++) { S[w] = T[w] & mk[w]; orv |= S[w]; }
                    alive = orv != 0;
                }
                ok = false;
                if (alive)
                    for (int w = 0; w < W; w++)
                        if (S[w] & top.last[w]) { ok = true; break; }
            }
            out += ok ? "YES\n" : "NO\n";
        }
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
