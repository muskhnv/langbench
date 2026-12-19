## Approach

**Parsing and validation.** A recursive-descent parser follows the grammar exactly. It builds an AST with literal/class/dot nodes (each a 256-bit character set), concatenation, alternation, and counted repetition `X{m,n}` (with `*`, `+`, `?` mapped to bounds). Every invalid case in the spec throws, including bad escapes, stray `]`/`}`, malformed or out-of-range bounds, empty or unterminated classes, and reversed ranges. Invalid patterns print `INVALID` and skip their `k` subject lines.

**Matching.** For each valid pattern with `k > 0`, I build a Glushkov (position) automaton:

- Counted repetition is expanded into copies, following the spec's rewriting. The number of positions is at most the pattern's size, which is at most 1000.
- Each position is a bitset over the positions, and the follow relation is stored as one bitset per position.
- Simulating a subject takes one step per character. The active set is ORed with the follow sets of its members and then masked by the positions that accept the current character. The cost per character is about |active| × (P/64), which fits the stated budget.
- A subject matches if it is empty and the root is nullable, or if the final active set intersects the last-position set.

Patterns with `k = 0` are only validated, never compiled, which keeps the work bounded.

I have not compiled or run this code. I traced the sample input by hand and the expected output agrees.

```cpp
#include <bits/stdc++.h>
using namespace std;

enum NT { EMPTYN, CHARN, CONCATN, ALTN, REPN };
struct Node {
    NT t = EMPTYN;
    bitset<256> cs;
    vector<int> ch;
    int mn = 0, mx = 0;
};

struct ParseError {};

static vector<Node> pool;
static string S;
static size_t POS = 0, N = 0;

static const string ESCS = "\\.[]()|*+?{}^-";
static bool isEsc(char c) { return ESCS.find(c) != string::npos; }

static int newNode(NT t) {
    pool.emplace_back();
    pool.back().t = t;
    return (int)pool.size() - 1;
}
static int charNode(unsigned char c) {
    int r = newNode(CHARN);
    pool[r].cs.set(c);
    return r;
}
static int mkRep(int a, int mn, int mx) {
    int r = newNode(REPN);
    pool[r].ch = {a};
    pool[r].mn = mn;
    pool[r].mx = mx;
    return r;
}

static int parseRegex();

static int parseClass() {
    POS++;  // skip '['
    bitset<256> set;
    bool neg = false;
    if (POS < N && S[POS] == '^') { neg = true; POS++; }
    int cnt = 0;
    while (true) {
        if (POS >= N) throw ParseError();
        if (S[POS] == ']') {
            if (cnt == 0) throw ParseError();
            POS++;
            break;
        }
        int x;
        if (S[POS] == '\\') {
            if (POS + 1 < N && isEsc(S[POS + 1])) { x = (unsigned char)S[POS + 1]; POS += 2; }
            else throw ParseError();
        } else {
            x = (unsigned char)S[POS]; POS++;
        }
        if (POS + 1 < N && S[POS] == '-' && S[POS + 1] != ']') {
            POS++;
            int y;
            if (S[POS] == '\\') {
                if (POS + 1 < N && isEsc(S[POS + 1])) { y = (unsigned char)S[POS + 1]; POS += 2; }
                else throw ParseError();
            } else {
                y = (unsigned char)S[POS]; POS++;
            }
            if (x > y) throw ParseError();
            for (int c = x; c <= y; c++) set.set(c);
        } else {
            set.set(x);
        }
        cnt++;
    }
    if (neg) set.flip();
    int r = newNode(CHARN);
    pool[r].cs = set;
    return r;
}

static int parseAtom() {
    char c = S[POS];
    if (c == '(') {
        POS++;
        int r = parseRegex();
        if (POS >= N || S[POS] != ')') throw ParseError();
        POS++;
        return r;
    }
    if (c == '.') {
        POS++;
        int r = newNode(CHARN);
        pool[r].cs.set();
        return r;
    }
    if (c == '\\') {
        if (POS + 1 < N && isEsc(S[POS + 1])) {
            int r = charNode((unsigned char)S[POS + 1]);
            POS += 2;
            return r;
        }
        throw ParseError();
    }
    if (c == '[') return parseClass();
    if (c == '*' || c == '+' || c == '?' || c == '{' || c == '}' || c == ']') throw ParseError();
    POS++;
    return charNode((unsigned char)c);
}

static int parsePiece() {
    int a = parseAtom();
    while (POS < N) {
        char c = S[POS];
        if (c == '*') { a = mkRep(a, 0, -1); POS++; }
        else if (c == '+') { a = mkRep(a, 1, -1); POS++; }
        else if (c == '?') { a = mkRep(a, 0, 1); POS++; }
        else if (c == '{') {
            size_t p = POS + 1;
            long long m = 0, n2 = 0;
            size_t st = p;
            while (p < N && isdigit((unsigned char)S[p])) {
                if (m <= 100000) m = m * 10 + (S[p] - '0');
                p++;
            }
            if (p == st) throw ParseError();
            if (p >= N) throw ParseError();
            if (S[p] == '}') {
                if (m > 100) throw ParseError();
                POS = p + 1;
                a = mkRep(a, (int)m, (int)m);
            } else if (S[p] == ',') {
                p++;
                if (p < N && S[p] == '}') {
                    if (m > 100) throw ParseError();
                    POS = p + 1;
                    a = mkRep(a, (int)m, -1);
                } else {
                    st = p;
                    while (p < N && isdigit((unsigned char)S[p])) {
                        if (n2 <= 100000) n2 = n2 * 10 + (S[p] - '0');
                        p++;
                    }
                    if (p == st) throw ParseError();
                    if (p >= N || S[p] != '}') throw ParseError();
                    if (m > 100 || n2 > 100 || m > n2) throw ParseError();
                    POS = p + 1;
                    a = mkRep(a, (int)m, (int)n2);
                }
            } else {
                throw ParseError();
            }
        } else break;
    }
    return a;
}

static int parseBranch() {
    vector<int> items;
    while (POS < N && S[POS] != '|' && S[POS] != ')') items.push_back(parsePiece());
    if (items.empty()) return newNode(EMPTYN);
    if (items.size() == 1) return items[0];
    int r = newNode(CONCATN);
    pool[r].ch = items;
    return r;
}

static int parseRegex() {
    vector<int> br;
    br.push_back(parseBranch());
    while (POS < N && S[POS] == '|') {
        POS++;
        br.push_back(parseBranch());
    }
    if (br.size() == 1) return br[0];
    int r = newNode(ALTN);
    pool[r].ch = br;
    return r;
}

static const long long LIM = 1000000000000LL;

static long long countPos(int id) {
    const Node &nd = pool[id];
    switch (nd.t) {
        case EMPTYN: return 0;
        case CHARN: return 1;
        case CONCATN:
        case ALTN: {
            long long s = 0;
            for (int c : nd.ch) s = min(s + countPos(c), LIM);
            return s;
        }
        case REPN: {
            long long c = countPos(nd.ch[0]);
            long long k = (nd.mx == -1) ? nd.mn + 1 : nd.mx;
            if (k == 0 || c == 0) return 0;
            return min(c * k, LIM);
        }
    }
    return 0;
}

// Glushkov construction
static int W = 1;
static vector<bitset<256>> cset;
static vector<uint64_t> fol;
static int posCnt = 0;

struct Info {
    bool nul;
    vector<int> fi, la;
};

static void setb(int l, int f) {
    fol[(size_t)l * W + f / 64] |= 1ULL << (f % 64);
}

static void concatAppend(Info &r, Info ci) {
    for (int l : r.la)
        for (int f : ci.fi) setb(l, f);
    if (r.nul) r.fi.insert(r.fi.end(), ci.fi.begin(), ci.fi.end());
    vector<int> nl;
    if (ci.nul) nl = r.la;
    nl.insert(nl.end(), ci.la.begin(), ci.la.end());
    r.la = move(nl);
    r.nul = r.nul && ci.nul;
}

static Info build(int id) {
    const Node &nd = pool[id];
    switch (nd.t) {
        case EMPTYN: return Info{true, {}, {}};
        case CHARN: {
            int p = posCnt++;
            cset[p] = nd.cs;
            return Info{false, {p}, {p}};
        }
        case CONCATN: {
            Info r{true, {}, {}};
            for (int c : nd.ch) concatAppend(r, build(c));
            return r;
        }
        case ALTN: {
            Info r{false, {}, {}};
            for (int c : nd.ch) {
                Info ci = build(c);
                r.nul = r.nul || ci.nul;
                r.fi.insert(r.fi.end(), ci.fi.begin(), ci.fi.end());
                r.la.insert(r.la.end(), ci.la.begin(), ci.la.end());
            }
            return r;
        }
        case REPN: {
            int c = nd.ch[0];
            int mn = nd.mn, mx = nd.mx;
            Info r{true, {}, {}};
            for (int i = 0; i < mn; i++) concatAppend(r, build(c));
            if (mx == -1) {
                Info ci = build(c);
                for (int l : ci.la)
                    for (int f : ci.fi) setb(l, f);
                ci.nul = true;
                concatAppend(r, ci);
            } else {
                for (int i = mn; i < mx; i++) {
                    Info ci = build(c);
                    ci.nul = true;
                    concatAppend(r, ci);
                }
            }
            return r;
        }
    }
    return Info{true, {}, {}};
}

static bool rootNul = false;
static vector<uint64_t> firstM, lastM, charM;

static void compilePattern(int root) {
    long long P = countPos(root);
    W = max(1, (int)((P + 63) / 64));
    cset.assign((size_t)P, bitset<256>());
    fol.assign((size_t)P * W, 0ULL);
    posCnt = 0;
    Info R = build(root);
    firstM.assign(W, 0ULL);
    lastM.assign(W, 0ULL);
    for (int f : R.fi) firstM[f / 64] |= 1ULL << (f % 64);
    for (int l : R.la) lastM[l / 64] |= 1ULL << (l % 64);
    rootNul = R.nul;
    charM.assign((size_t)128 * W, 0ULL);
    for (int p = 0; p < posCnt; p++) {
        for (int c = 0; c < 128; c++) {
            if (cset[p][c]) charM[(size_t)c * W + p / 64] |= 1ULL << (p % 64);
        }
    }
}

static bool matchSub(const string &t) {
    if (t.empty()) return rootNul;
    vector<uint64_t> cur(W, 0ULL), nxt(W, 0ULL);
    for (size_t i = 0; i < t.size(); i++) {
        unsigned char c = (unsigned char)t[i];
        const uint64_t *cm;
        static const uint64_t zeroRow[1] = {0};
        bool badChar = c >= 128;
        if (badChar) {
            return false;  // subjects are printable ASCII; defensive
        }
        cm = &charM[(size_t)c * W];
        (void)zeroRow;
        if (i == 0) {
            for (int k = 0; k < W; k++) nxt[k] = firstM[k] & cm[k];
        } else {
            fill(nxt.begin(), nxt.end(), 0ULL);
            for (int w = 0; w < W; w++) {
                uint64_t x = cur[w];
                while (x) {
                    int b = __builtin_ctzll(x);
                    x &= x - 1;
                    int p = w * 64 + b;
                    const uint64_t *f = &fol[(size_t)p * W];
                    for (int k = 0; k < W; k++) nxt[k] |= f[k];
                }
            }
            for (int k = 0; k < W; k++) nxt[k] &= cm[k];
        }
        bool any = false;
        for (int k = 0; k < W; k++)
            if (nxt[k]) { any = true; break; }
        if (!any) return false;
        swap(cur, nxt);
    }
    for (int k = 0; k < W; k++)
        if (cur[k] & lastM[k]) return true;
    return false;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    vector<string> lines;
    string line;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
    }
    string out;
    size_t idx = 0;
    while (idx < lines.size()) {
        string pat = lines[idx++];
        if (idx >= lines.size()) break;
        long long k = 0;
        for (char ch : lines[idx]) {
            if (isdigit((unsigned char)ch)) k = k * 10 + (ch - '0');
        }
        idx++;

        S = pat;
        N = S.size();
        POS = 0;
        pool.clear();
        bool ok = true;
        int root = -1;
        try {
            root = parseRegex();
            if (POS < N) throw ParseError();
        } catch (ParseError &) {
            ok = false;
        }
        if (!ok) {
            out += "INVALID\n";
            idx += (size_t)k;
            continue;
        }
        if (k == 0) continue;
        compilePattern(root);
        for (long long j = 0; j < k; j++) {
            string subj = (idx < lines.size()) ? lines[idx] : string();
            idx++;
            out += matchSub(subj) ? "YES\n" : "NO\n";
        }
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```