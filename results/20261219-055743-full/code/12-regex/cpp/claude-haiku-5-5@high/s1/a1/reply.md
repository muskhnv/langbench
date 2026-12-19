The matcher parses each pattern into an AST, compiles it to a Thompson-style NFA with counted repeats expanded, and runs a lazily built DFA over each subject. The DFA cache is flushed if it grows past a fixed limit, which bounds memory. Invalid patterns are detected during parsing and print `INVALID`, and their subject lines are still consumed. I have not compiled or run this against the sample.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Invalid {};

struct Node {
    int kind;  // 0 empty, 1 charset, 2 concat, 3 alt, 4 repeat
    bitset<128> cs;
    int mn = 0, mx = 0;
    vector<Node> ch;
};

static bool isEscapable(char c) {
    return c != 0 && string("\\.[]()|*+?{}^-").find(c) != string::npos;
}

struct Parser {
    const string& s;
    size_t pos = 0, n;
    Parser(const string& str) : s(str), n(str.size()) {}

    Node parseRegex(int depth) {
        if (depth > 120) throw Invalid();
        Node first = parseBranch(depth);
        if (pos >= n || s[pos] != '|') return first;
        Node alt; alt.kind = 3;
        alt.ch.push_back(move(first));
        while (pos < n && s[pos] == '|') {
            pos++;
            alt.ch.push_back(parseBranch(depth));
        }
        return alt;
    }

    Node parseBranch(int depth) {
        vector<Node> items;
        while (pos < n && s[pos] != '|' && s[pos] != ')') {
            Node atom = parseAtom(depth);
            while (pos < n && (s[pos] == '*' || s[pos] == '+' || s[pos] == '?' || s[pos] == '{')) {
                atom = parseQuant(move(atom));
            }
            items.push_back(move(atom));
        }
        if (items.empty()) { Node e; e.kind = 0; return e; }
        if (items.size() == 1) return move(items[0]);
        Node cat; cat.kind = 2; cat.ch = move(items);
        return cat;
    }

    Node parseAtom(int depth) {
        char c = s[pos];
        Node r; r.kind = 1;
        if (c == '(') {
            pos++;
            Node inner = parseRegex(depth + 1);
            if (pos >= n || s[pos] != ')') throw Invalid();
            pos++;
            return inner;
        }
        if (c == '.') { r.cs.set(); pos++; return r; }
        if (c == '\\') {
            if (pos + 1 >= n || !isEscapable(s[pos + 1])) throw Invalid();
            r.cs.set((unsigned char)s[pos + 1]);
            pos += 2;
            return r;
        }
        if (c == '[') return parseClass();
        if (string("]}{*+?)|").find(c) != string::npos) throw Invalid();
        r.cs.set((unsigned char)c);
        pos++;
        return r;
    }

    int readNum() {
        int v = 0;
        while (pos < n && s[pos] >= '0' && s[pos] <= '9') {
            v = min(v * 10 + (s[pos] - '0'), 100000);
            pos++;
        }
        return v;
    }

    Node parseQuant(Node atom) {
        char q = s[pos];
        int mn, mx;
        if (q == '*') { mn = 0; mx = -1; pos++; }
        else if (q == '+') { mn = 1; mx = -1; pos++; }
        else if (q == '?') { mn = 0; mx = 1; pos++; }
        else {
            pos++;
            if (pos >= n || !(s[pos] >= '0' && s[pos] <= '9')) throw Invalid();
            mn = readNum();
            if (pos < n && s[pos] == '}') { pos++; mx = mn; }
            else if (pos < n && s[pos] == ',') {
                pos++;
                if (pos < n && s[pos] == '}') { pos++; mx = -1; }
                else {
                    if (pos >= n || !(s[pos] >= '0' && s[pos] <= '9')) throw Invalid();
                    mx = readNum();
                    if (pos >= n || s[pos] != '}') throw Invalid();
                    pos++;
                    if (mn > mx) throw Invalid();
                }
            } else throw Invalid();
            if (mn > 100 || mx > 100) throw Invalid();
        }
        Node r; r.kind = 4; r.mn = mn; r.mx = mx;
        r.ch.push_back(move(atom));
        return r;
    }

    int classChar() {
        if (pos >= n) throw Invalid();
        if (s[pos] == '\\') {
            if (pos + 1 >= n || !isEscapable(s[pos + 1])) throw Invalid();
            int c = (unsigned char)s[pos + 1];
            pos += 2;
            return c;
        }
        if (s[pos] == ']') throw Invalid();
        int c = (unsigned char)s[pos];
        pos++;
        return c;
    }

    Node parseClass() {
        pos++;  // '['
        bool neg = false;
        if (pos < n && s[pos] == '^') { neg = true; pos++; }
        bitset<128> set;
        bool any = false;
        while (true) {
            if (pos >= n) throw Invalid();
            if (s[pos] == ']') { pos++; break; }
            int x = classChar();
            if (pos < n && s[pos] == '-' && !(pos + 1 < n && s[pos + 1] == ']')) {
                pos++;
                int y = classChar();
                if (x > y) throw Invalid();
                for (int c = x; c <= y; c++) set.set(c);
            } else {
                set.set(x);
            }
            any = true;
        }
        if (!any) throw Invalid();
        if (neg) set.flip();
        Node r; r.kind = 1; r.cs = set;
        return r;
    }
};

struct St { int type; bitset<128> cs; int o1, o2; };  // 0 CHAR, 1 SPLIT, 2 MATCH
vector<St> nfa;

int newSt(int type, const bitset<128>& cs, int o1, int o2) {
    nfa.push_back(St{type, cs, o1, o2});
    return (int)nfa.size() - 1;
}

int comp(const Node& nd, int nx) {
    switch (nd.kind) {
    case 0: return nx;
    case 1: return newSt(0, nd.cs, nx, -1);
    case 2: {
        int cur = nx;
        for (int i = (int)nd.ch.size() - 1; i >= 0; i--) cur = comp(nd.ch[i], cur);
        return cur;
    }
    case 3: {
        vector<int> st;
        for (auto& c : nd.ch) st.push_back(comp(c, nx));
        int cur = st.back();
        for (int i = (int)st.size() - 2; i >= 0; i--) cur = newSt(1, bitset<128>(), st[i], cur);
        return cur;
    }
    case 4: {
        int cur = nx;
        const Node& body = nd.ch[0];
        if (nd.mx == -1) {
            int L = newSt(1, bitset<128>(), -1, cur);
            int b = comp(body, L);
            nfa[L].o1 = b;
            cur = L;
        } else {
            for (int i = 0; i < nd.mx - nd.mn; i++) {
                int b = comp(body, cur);
                cur = newSt(1, bitset<128>(), b, cur);
            }
        }
        for (int i = 0; i < nd.mn; i++) cur = comp(body, cur);
        return cur;
    }
    }
    return nx;
}

struct DS { vector<int> list; bool acc; array<int, 128> tr; };
vector<DS> dst;
map<vector<int>, int> dmap;
int gen = 0;
const size_t LIMIT = 3000;
vector<int> vis;
int stampCnt = 0;

void closeFrom(const vector<int>& seeds, vector<int>& out) {
    stampCnt++;
    vector<int> stk(seeds.begin(), seeds.end());
    while (!stk.empty()) {
        int x = stk.back();
        stk.pop_back();
        if (vis[x] == stampCnt) continue;
        vis[x] = stampCnt;
        if (nfa[x].type == 1) {
            stk.push_back(nfa[x].o2);
            stk.push_back(nfa[x].o1);
        } else {
            out.push_back(x);
        }
    }
    sort(out.begin(), out.end());
}

int intern(const vector<int>& L) {
    auto it = dmap.find(L);
    if (it != dmap.end()) return it->second;
    DS d;
    d.list = L;
    d.acc = !L.empty() && L[0] == 0;
    d.tr.fill(-2);
    dst.push_back(move(d));
    int id = (int)dst.size() - 1;
    dmap.emplace(L, id);
    return id;
}

int step(int d, int c) {
    int t = dst[d].tr[c];
    if (t != -2) return t;
    vector<int> seeds;
    for (int s : dst[d].list)
        if (nfa[s].type == 0 && nfa[s].cs[c]) seeds.push_back(nfa[s].o1);
    vector<int> out;
    if (!seeds.empty()) closeFrom(seeds, out);
    if (out.empty()) {
        dst[d].tr[c] = -1;
        return -1;
    }
    bool flushed = false;
    if (dst.size() >= LIMIT) {
        dst.clear();
        dmap.clear();
        gen++;
        flushed = true;
    }
    int res = intern(out);
    if (!flushed) dst[d].tr[c] = res;
    return res;
}

int main() {
    vector<string> lines;
    string line;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        lines.push_back(line);
    }
    size_t idx = 0;
    string out;
    while (idx < lines.size()) {
        string pat = lines[idx++];
        if (idx >= lines.size()) break;
        int k = 0;
        {
            const string& cl = lines[idx++];
            for (char ch : cl)
                if (ch >= '0' && ch <= '9') k = k * 10 + (ch - '0');
        }
        vector<string> subj;
        for (int i = 0; i < k; i++) {
            if (idx < lines.size()) subj.push_back(lines[idx++]);
            else subj.push_back("");
        }

        bool valid = true;
        Node root;
        try {
            Parser P(pat);
            root = P.parseRegex(0);
            if (P.pos != P.n) throw Invalid();
        } catch (Invalid&) {
            valid = false;
        }
        if (!valid) {
            out += "INVALID\n";
            continue;
        }

        nfa.clear();
        newSt(2, bitset<128>(), -1, -1);  // MATCH is state 0
        int startN = comp(root, 0);
        vis.assign(nfa.size(), 0);
        stampCnt = 0;
        dst.clear();
        dmap.clear();
        gen = 0;

        vector<int> startList;
        closeFrom(vector<int>{startN}, startList);
        int startId = -1, startGen = -1;

        for (auto& sub : subj) {
            if (startId < 0 || startGen != gen) {
                startId = intern(startList);
                startGen = gen;
            }
            int d = startId;
            bool ok = true;
            for (char ch : sub) {
                unsigned char c = (unsigned char)ch;
                if (c >= 128) { ok = false; break; }
                int nd = step(d, c);
                if (nd < 0) { ok = false; break; }
                d = nd;
            }
            out += (ok && dst[d].acc) ? "YES\n" : "NO\n";
        }
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```