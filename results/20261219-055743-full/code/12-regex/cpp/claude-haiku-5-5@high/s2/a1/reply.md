## Approach

**Parsing.** A recursive-descent parser follows the grammar (alternation, branch, piece, atom) and throws on any invalid construct. It builds an AST of EMPTY, charset, concatenation, alternation and repeat nodes. Literals, escapes, dots and classes all become 128-bit charsets. Bounds are capped so huge digit strings are rejected.

**Simplification.** Any subtree whose language is exactly {ε} becomes EMPTY: `X{0}`, empty groups, and repeats of such nodes. This keeps the automaton small for adversarial inputs like `(){0,100}{0,100}{0,100}`. The invariant "EMPTY iff language is {ε}" holds by induction.

**NFA.** Thompson-style construction in continuation-passing form. Repeats are expanded by copying the child: `X{m,}` is m copies followed by a star, and `X{m,n}` is m copies followed by n−m nested optional copies. Epsilon cycles from nullable bodies are handled by the closure's visited marks.

**Matching.** A lazily built DFA caches subset states and transitions (keyed by 128 ASCII values). Each subject runs in amortized O(length). If the cache exceeds 2000 states it is cleared and rebuilt on demand, which keeps memory bounded while staying correct. Subjects are matched whole: accept only if the final state contains the MATCH state, and stop early on an empty set.

**Input.** Lines are read with `getline`, with any trailing `\r` stripped. For an invalid pattern, the k subject lines are still consumed and ignored.

I checked the sample by hand: the tricky cases are the empty pattern line, which is itself a valid pattern and not a separator, and `a+?` matching the empty string. I did not compile or run the program.

```cpp
#include <bits/stdc++.h>
using namespace std;

// ---------- AST ----------
// types: 0 EMPTY, 1 CS, 2 CAT, 3 ALT, 4 REP
struct Node {
    int type;
    bitset<128> cs;
    vector<int> kids;
    int mn, mx;
};
vector<Node> nodes;
struct Invalid {};
string P;
size_t pos;

int addNode(Node&& n) {
    nodes.push_back(std::move(n));
    return (int)nodes.size() - 1;
}
int mkEmpty() {
    Node n; n.type = 0; n.mn = n.mx = 0;
    return addNode(std::move(n));
}
int mkCS(const bitset<128>& cs) {
    Node n; n.type = 1; n.cs = cs; n.mn = n.mx = 0;
    return addNode(std::move(n));
}
int mkCat(const vector<int>& items) {
    vector<int> f;
    for (int x : items) if (nodes[x].type != 0) f.push_back(x);
    if (f.empty()) return mkEmpty();
    if (f.size() == 1) return f[0];
    Node n; n.type = 2; n.kids = f; n.mn = n.mx = 0;
    return addNode(std::move(n));
}
int mkAlt(const vector<int>& alts) {
    if (alts.size() == 1) return alts[0];
    bool allEmpty = true;
    for (int x : alts) if (nodes[x].type != 0) allEmpty = false;
    if (allEmpty) return mkEmpty();
    Node n; n.type = 3; n.kids = alts; n.mn = n.mx = 0;
    return addNode(std::move(n));
}
int mkRep(int child, int mn, int mx) {
    if (mx == 0 || nodes[child].type == 0) return mkEmpty();
    Node n; n.type = 4; n.kids = {child}; n.mn = mn; n.mx = mx;
    return addNode(std::move(n));
}

bool isEsc(char c) {
    if (c == 0) return false;
    return string("\\.[]()|*+?{}^-").find(c) != string::npos;
}

int parseRegex();

char readClassChar() {
    if (pos >= P.size()) throw Invalid();
    if (P[pos] == '\\') {
        pos++;
        if (pos >= P.size() || !isEsc(P[pos])) throw Invalid();
        char c = P[pos++];
        return c;
    }
    return P[pos++];
}

int parseClass() {
    pos++; // skip '['
    bool neg = false;
    if (pos < P.size() && P[pos] == '^') { neg = true; pos++; }
    bitset<128> cs;
    int items = 0;
    while (true) {
        if (pos >= P.size()) throw Invalid();
        if (P[pos] == ']') {
            if (items == 0) throw Invalid();
            pos++;
            break;
        }
        int x = (unsigned char)readClassChar();
        if (pos + 1 < P.size() && P[pos] == '-' && P[pos + 1] != ']') {
            pos++; // skip '-'
            int y = (unsigned char)readClassChar();
            if (x > y) throw Invalid();
            for (int c = x; c <= y; c++) cs.set(c);
        } else {
            cs.set(x);
        }
        items++;
    }
    if (neg) cs.flip();
    return mkCS(cs);
}

int parseAtom() {
    char c = P[pos];
    if (c == '(') {
        pos++;
        int r = parseRegex();
        if (pos >= P.size() || P[pos] != ')') throw Invalid();
        pos++;
        return r;
    }
    if (c == '.') {
        pos++;
        bitset<128> cs; cs.set();
        return mkCS(cs);
    }
    if (c == '\\') {
        pos++;
        if (pos >= P.size() || !isEsc(P[pos])) throw Invalid();
        bitset<128> cs;
        cs.set((unsigned char)P[pos]);
        pos++;
        return mkCS(cs);
    }
    if (c == '[') return parseClass();
    if (c == '*' || c == '+' || c == '?' || c == '{' || c == '}' || c == ']') throw Invalid();
    bitset<128> cs;
    cs.set((unsigned char)c);
    pos++;
    return mkCS(cs);
}

int parsePiece() {
    int a = parseAtom();
    while (pos < P.size() && (P[pos] == '*' || P[pos] == '+' || P[pos] == '?' || P[pos] == '{')) {
        char q = P[pos];
        if (q == '*') { pos++; a = mkRep(a, 0, -1); }
        else if (q == '+') { pos++; a = mkRep(a, 1, -1); }
        else if (q == '?') { pos++; a = mkRep(a, 0, 1); }
        else {
            pos++;
            auto readNum = [&](long long& v) -> bool {
                size_t st = pos;
                v = 0;
                while (pos < P.size() && isdigit((unsigned char)P[pos])) {
                    v = min(v * 10 + (P[pos] - '0'), (long long)1000000);
                    pos++;
                }
                return pos > st;
            };
            long long m, n;
            if (!readNum(m)) throw Invalid();
            if (pos >= P.size()) throw Invalid();
            if (P[pos] == '}') {
                pos++;
                n = m;
            } else if (P[pos] == ',') {
                pos++;
                if (pos < P.size() && P[pos] == '}') {
                    pos++;
                    n = -1;
                } else {
                    if (!readNum(n)) throw Invalid();
                    if (pos >= P.size() || P[pos] != '}') throw Invalid();
                    pos++;
                }
            } else {
                throw Invalid();
            }
            if (m > 100) throw Invalid();
            if (n != -1 && n > 100) throw Invalid();
            if (n != -1 && m > n) throw Invalid();
            a = mkRep(a, (int)m, (int)n);
        }
    }
    return a;
}

int parseBranch() {
    vector<int> items;
    while (pos < P.size() && P[pos] != '|' && P[pos] != ')') {
        items.push_back(parsePiece());
    }
    return mkCat(items);
}

int parseRegex() {
    vector<int> alts;
    alts.push_back(parseBranch());
    while (pos < P.size() && P[pos] == '|') {
        pos++;
        alts.push_back(parseBranch());
    }
    return mkAlt(alts);
}

// ---------- NFA ----------
struct NS {
    int type; // 0 CHAR, 1 SPLIT, 2 MATCH
    bitset<128> cs;
    int o1, o2;
};
vector<NS> ns;

int addState(int type, const bitset<128>& cs, int o1, int o2) {
    NS s; s.type = type; s.cs = cs; s.o1 = o1; s.o2 = o2;
    ns.push_back(s);
    return (int)ns.size() - 1;
}

int compile(int id, int nxt) {
    int type = nodes[id].type;
    if (type == 0) return nxt;
    if (type == 1) {
        bitset<128> cs = nodes[id].cs;
        return addState(0, cs, nxt, -1);
    }
    if (type == 2) {
        int cur = nxt;
        for (int i = (int)nodes[id].kids.size() - 1; i >= 0; i--)
            cur = compile(nodes[id].kids[i], cur);
        return cur;
    }
    if (type == 3) {
        vector<int> kids = nodes[id].kids;
        vector<int> st;
        for (int k : kids) st.push_back(compile(k, nxt));
        int cur = st[0];
        for (size_t i = 1; i < st.size(); i++) {
            cur = addState(1, bitset<128>(), cur, st[i]);
        }
        return cur;
    }
    // REP
    int child = nodes[id].kids[0];
    int mn = nodes[id].mn, mx = nodes[id].mx;
    int cur;
    if (mx == -1) {
        int L = addState(1, bitset<128>(), -1, nxt);
        int body = compile(child, L);
        ns[L].o1 = body;
        cur = L;
    } else {
        cur = nxt;
        for (int i = 0; i < mx - mn; i++) {
            int body = compile(child, cur);
            cur = addState(1, bitset<128>(), body, nxt);
        }
    }
    for (int i = 0; i < mn; i++) cur = compile(child, cur);
    return cur;
}

// ---------- closure / DFA ----------
vector<int> markv;
int stampv = 0;

vector<int> closureOf(const vector<int>& seeds) {
    stampv++;
    vector<int> st(seeds), res;
    while (!st.empty()) {
        int x = st.back();
        st.pop_back();
        if (x < 0) continue;
        if (markv[x] == stampv) continue;
        markv[x] = stampv;
        if (ns[x].type == 1) {
            st.push_back(ns[x].o1);
            st.push_back(ns[x].o2);
        } else {
            res.push_back(x);
        }
    }
    sort(res.begin(), res.end());
    return res;
}

struct DS {
    vector<int> set;
    bool acc;
    int nxt[128];
};
vector<DS> ds;
map<vector<int>, int> dmap;
vector<int> startSet;
const size_t LIMIT = 2000;

int getId(const vector<int>& set) {
    auto it = dmap.find(set);
    if (it != dmap.end()) return it->second;
    DS d;
    d.set = set;
    d.acc = false;
    for (int x : set) if (ns[x].type == 2) d.acc = true;
    for (int i = 0; i < 128; i++) d.nxt[i] = -1;
    ds.push_back(d);
    int id = (int)ds.size() - 1;
    dmap[set] = id;
    return id;
}

int step(int& cur, int c) {
    vector<int> seeds;
    for (int s : ds[cur].set) {
        if (ns[s].type == 0 && ns[s].cs.test(c)) seeds.push_back(ns[s].o1);
    }
    vector<int> T = closureOf(seeds);
    if (ds.size() >= LIMIT) {
        vector<int> S = ds[cur].set;
        ds.clear();
        dmap.clear();
        cur = getId(S);
    }
    int tid = getId(T);
    ds[cur].nxt[c] = tid;
    return tid;
}

bool matches(const string& s) {
    int cur = getId(startSet);
    for (unsigned char c : s) {
        if (c >= 128) return false;
        if (ds[cur].set.empty()) return false;
        int t = ds[cur].nxt[c];
        if (t < 0) t = step(cur, c);
        cur = t;
    }
    return ds[cur].acc;
}

// ---------- main ----------
bool readLine(string& s) {
    if (!getline(cin, s)) { s.clear(); return false; }
    if (!s.empty() && s.back() == '\r') s.pop_back();
    return true;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string out;
    string pat, kl, sub;
    while (true) {
        if (!readLine(pat)) break;
        readLine(kl);
        long long k = 0;
        for (char ch : kl) if (isdigit((unsigned char)ch)) k = k * 10 + (ch - '0');

        nodes.clear();
        bool valid = true;
        int root = -1;
        try {
            P = pat;
            pos = 0;
            root = parseRegex();
            if (pos != P.size()) throw Invalid();
        } catch (Invalid&) {
            valid = false;
        }
        if (!valid) {
            out += "INVALID\n";
            for (long long i = 0; i < k; i++) readLine(sub);
            continue;
        }
        ns.clear();
        int m = addState(2, bitset<128>(), -1, -1);
        int start = compile(root, m);
        markv.assign(ns.size(), 0);
        stampv = 0;
        ds.clear();
        dmap.clear();
        startSet = closureOf(vector<int>{start});
        for (long long i = 0; i < k; i++) {
            readLine(sub);
            out += matches(sub) ? "YES\n" : "NO\n";
        }
    }
    cout << out;
    return 0;
}
```