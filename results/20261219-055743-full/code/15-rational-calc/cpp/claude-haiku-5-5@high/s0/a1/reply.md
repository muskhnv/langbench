```cpp
#include <bits/stdc++.h>
using namespace std;

typedef uint64_t u64;
typedef unsigned __int128 u128;
typedef __int128 i128;
typedef vector<u64> Mag;

struct SynErr {};
struct EvalErr { string msg; };

static void trim(Mag& a) { while (!a.empty() && a.back() == 0) a.pop_back(); }
static bool isOne(const Mag& a) { return a.size() == 1 && a[0] == 1; }

static int cmpMag(const Mag& a, const Mag& b) {
    if (a.size() != b.size()) return a.size() < b.size() ? -1 : 1;
    for (size_t i = a.size(); i-- > 0;)
        if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
}

static Mag addMag(const Mag& a, const Mag& b) {
    const Mag& x = a.size() >= b.size() ? a : b;
    const Mag& y = a.size() >= b.size() ? b : a;
    Mag r(x.size() + 1, 0);
    u64 c = 0;
    for (size_t i = 0; i < x.size(); ++i) {
        u128 s = (u128)x[i] + (i < y.size() ? y[i] : 0) + c;
        r[i] = (u64)s;
        c = (u64)(s >> 64);
    }
    r[x.size()] = c;
    trim(r);
    return r;
}

static Mag subMag(const Mag& a, const Mag& b) {
    Mag r(a.size(), 0);
    u64 bor = 0;
    for (size_t i = 0; i < a.size(); ++i) {
        u64 y = i < b.size() ? b[i] : 0;
        u128 t = (u128)a[i] - y - bor;
        r[i] = (u64)t;
        bor = (u64)((t >> 127) & 1);
    }
    trim(r);
    return r;
}

static Mag mulMag(const Mag& a, const Mag& b) {
    if (a.empty() || b.empty()) return Mag();
    Mag r(a.size() + b.size(), 0);
    for (size_t i = 0; i < a.size(); ++i) {
        u64 c = 0;
        for (size_t j = 0; j < b.size(); ++j) {
            u128 t = (u128)a[i] * b[j] + r[i + j] + c;
            r[i + j] = (u64)t;
            c = (u64)(t >> 64);
        }
        r[i + b.size()] = c;
    }
    trim(r);
    return r;
}

static void mulAddSmall(Mag& a, u64 m, u64 add) {
    u64 c = add;
    for (auto& x : a) {
        u128 t = (u128)x * m + c;
        x = (u64)t;
        c = (u64)(t >> 64);
    }
    if (c) a.push_back(c);
}

static u64 divSmall(const Mag& a, u64 d, Mag& q) {
    q.assign(a.size(), 0);
    u64 rem = 0;
    for (size_t i = a.size(); i-- > 0;) {
        u128 cur = ((u128)rem << 64) | a[i];
        q[i] = (u64)(cur / d);
        rem = (u64)(cur % d);
    }
    trim(q);
    return rem;
}

static Mag shlBits(const Mag& a, int s) {
    Mag r(a.size() + 1, 0);
    for (size_t i = 0; i < a.size(); ++i) {
        r[i] |= a[i] << s;
        if (s) r[i + 1] = a[i] >> (64 - s);
    }
    return r;
}

static Mag shrBits(const Mag& a, int s) {
    Mag r(a.size(), 0);
    for (size_t i = 0; i < a.size(); ++i) {
        r[i] = a[i] >> s;
        if (s && i + 1 < a.size()) r[i] |= a[i + 1] << (64 - s);
    }
    trim(r);
    return r;
}

static void divMag(const Mag& a, const Mag& b, Mag& q, Mag& r) {
    if (cmpMag(a, b) < 0) { q.clear(); r = a; return; }
    if (b.size() == 1) {
        u64 rm = divSmall(a, b[0], q);
        r.clear();
        if (rm) r.push_back(rm);
        return;
    }
    size_t n = b.size(), N = a.size(), m = N - n;
    int s = __builtin_clzll(b.back());
    Mag v = shlBits(b, s);
    v.resize(n);
    Mag u = shlBits(a, s);
    q.assign(m + 1, 0);
    const u128 BASE = (u128)1 << 64;
    for (long long j = (long long)m; j >= 0; --j) {
        size_t jj = (size_t)j;
        u128 num = ((u128)u[jj + n] << 64) | u[jj + n - 1];
        u128 qhat = num / v[n - 1];
        u128 rhat = num % v[n - 1];
        while (qhat >= BASE || qhat * v[n - 2] > ((rhat << 64) | u[jj + n - 2])) {
            qhat--;
            rhat += v[n - 1];
            if (rhat >= BASE) break;
        }
        u64 qh = (u64)qhat;
        u64 carry = 0, borrow = 0;
        for (size_t i = 0; i < n; ++i) {
            u128 p = (u128)qh * v[i] + carry;
            carry = (u64)(p >> 64);
            u64 pl = (u64)p;
            u128 t = (u128)u[i + jj] - pl - borrow;
            u[i + jj] = (u64)t;
            borrow = (u64)((t >> 127) & 1);
        }
        u128 t = (u128)u[jj + n] - carry - borrow;
        u[jj + n] = (u64)t;
        if ((t >> 127) & 1) {
            qh--;
            u64 c = 0;
            for (size_t i = 0; i < n; ++i) {
                u128 s2 = (u128)u[i + jj] + v[i] + c;
                u[i + jj] = (u64)s2;
                c = (u64)(s2 >> 64);
            }
            u[jj + n] += c;
        }
        q[jj] = qh;
    }
    Mag rr(u.begin(), u.begin() + n);
    trim(rr);
    r = shrBits(rr, s);
    trim(q);
}

static Mag divExact(const Mag& a, const Mag& b) {
    Mag q, r;
    divMag(a, b, q, r);
    return q;
}

static u64 gcd64(u64 a, u64 b) {
    while (b) { u64 t = a % b; a = b; b = t; }
    return a;
}

static int bitlen(const Mag& a) {
    if (a.empty()) return 0;
    return 64 * (int)(a.size() - 1) + (64 - __builtin_clzll(a.back()));
}

static u64 get64(const Mag& a, int s) {
    size_t w = (size_t)(s / 64);
    int o = s % 64;
    u64 lo = w < a.size() ? a[w] : 0;
    u64 hi = (w + 1) < a.size() ? a[w + 1] : 0;
    if (o == 0) return lo;
    return (lo >> o) | (hi << (64 - o));
}

static Mag fromU128(u128 x) {
    Mag r = {(u64)x, (u64)(x >> 64)};
    trim(r);
    return r;
}

struct Int { bool neg = false; Mag m; };

static Int makeInt(bool neg, Mag m) {
    trim(m);
    Int r;
    r.neg = neg && !m.empty();
    r.m = std::move(m);
    return r;
}

static Int addInt(const Int& a, const Int& b) {
    if (a.neg == b.neg) return makeInt(a.neg, addMag(a.m, b.m));
    int c = cmpMag(a.m, b.m);
    if (c == 0) return Int();
    if (c > 0) return makeInt(a.neg, subMag(a.m, b.m));
    return makeInt(b.neg, subMag(b.m, a.m));
}

static Int negInt(Int a) {
    if (!a.m.empty()) a.neg = !a.neg;
    return a;
}

static Int mulInt(const Int& a, const Int& b) {
    return makeInt(a.neg != b.neg, mulMag(a.m, b.m));
}

static Int mulSigned(i128 c, const Mag& m) {
    bool neg = c < 0;
    u128 mag = neg ? (u128)(-c) : (u128)c;
    return makeInt(neg, mulMag(fromU128(mag), m));
}

static Mag gcdMag(Mag u, Mag v) {
    if (cmpMag(u, v) < 0) std::swap(u, v);
    while (v.size() > 1) {
        if (cmpMag(u, v) < 0) std::swap(u, v);
        int sh = bitlen(u) - 64;
        i128 x = get64(u, sh), y = get64(v, sh);
        i128 A = 1, B = 0, C = 0, D = 1;
        while (true) {
            if (y + C == 0 || y + D == 0) break;
            i128 q = (x + A) / (y + C);
            i128 qq = (x + B) / (y + D);
            if (q != qq) break;
            i128 T = A - q * C; A = C; C = T;
            T = B - q * D; B = D; D = T;
            T = x - q * y; x = y; y = T;
        }
        if (B == 0) {
            Mag q, r;
            divMag(u, v, q, r);
            u = std::move(v);
            v = std::move(r);
        } else {
            Int nu = addInt(mulSigned(A, u), mulSigned(B, v));
            Int nv = addInt(mulSigned(C, u), mulSigned(D, v));
            u = std::move(nu.m);
            v = std::move(nv.m);
        }
    }
    if (v.empty()) return u;
    Mag q;
    u64 rem = divSmall(u, v[0], q);
    return Mag{gcd64(v[0], rem)};
}

static Mag powMag(Mag b, unsigned e) {
    Mag r = {1};
    while (e) {
        if (e & 1) r = mulMag(r, b);
        e >>= 1;
        if (e) b = mulMag(b, b);
    }
    return r;
}

static string toStr(const Mag& m) {
    if (m.empty()) return "0";
    vector<u64> chunks;
    Mag cur = m;
    while (!cur.empty()) {
        Mag q;
        u64 r = divSmall(cur, 1000000000000000000ULL, q);
        chunks.push_back(r);
        cur = q;
    }
    string s = to_string(chunks.back());
    for (size_t i = chunks.size() - 1; i-- > 0;) {
        string t = to_string(chunks[i]);
        s += string(18 - t.size(), '0') + t;
    }
    return s;
}

static Mag fromDec(const string& s) {
    Mag r;
    for (char ch : s) mulAddSmall(r, 10, (u64)(ch - '0'));
    return r;
}

struct Rat { Int p; Mag q; };

static Rat makeRat(Int p, Mag q) {
    Mag g = gcdMag(p.m, q);
    if (!isOne(g)) {
        p.m = divExact(p.m, g);
        q = divExact(q, g);
    }
    return Rat{p, q};
}

static Rat intRat(bool neg, Mag m) {
    return Rat{makeInt(neg, std::move(m)), Mag{1}};
}

static Rat addRat(const Rat& a, const Rat& b) {
    Int p = addInt(mulInt(a.p, Int{false, b.q}), mulInt(b.p, Int{false, a.q}));
    Mag q = mulMag(a.q, b.q);
    return makeRat(p, q);
}

static Rat negRat(Rat a) {
    a.p = negInt(a.p);
    return a;
}

static Rat subRat(const Rat& a, const Rat& b) {
    return addRat(a, Rat{negInt(b.p), b.q});
}

static Rat mulRat(const Rat& a, const Rat& b) {
    Mag g1 = gcdMag(a.p.m, b.q);
    Mag g2 = gcdMag(b.p.m, a.q);
    Mag an = divExact(a.p.m, g1), bq = divExact(b.q, g1);
    Mag bn = divExact(b.p.m, g2), aq = divExact(a.q, g2);
    return Rat{makeInt(a.p.neg != b.p.neg, mulMag(an, bn)), mulMag(aq, bq)};
}

static Rat divRat(const Rat& a, const Rat& b) {
    Mag g1 = gcdMag(a.p.m, b.p.m);
    Mag g2 = gcdMag(b.q, a.q);
    Mag num = mulMag(divExact(a.p.m, g1), divExact(b.q, g2));
    Mag den = mulMag(divExact(a.q, g2), divExact(b.p.m, g1));
    return Rat{makeInt(a.p.neg != b.p.neg, num), den};
}

static Rat powRat(const Rat& a, int n) {
    int m = n < 0 ? -n : n;
    Mag P = powMag(a.p.m, (unsigned)m);
    Mag Q = powMag(a.q, (unsigned)m);
    bool sneg = a.p.neg && (m & 1);
    if (n >= 0) return Rat{makeInt(sneg, P), Q};
    return Rat{makeInt(sneg, Q), P};
}

static Rat floorRat(const Rat& a) {
    Mag q, r;
    divMag(a.p.m, a.q, q, r);
    if (!a.p.neg) return intRat(false, q);
    if (r.empty()) return intRat(true, q);
    return intRat(true, addMag(q, Mag{1}));
}

static Rat ceilRat(const Rat& a) {
    Rat na{negInt(a.p), a.q};
    return negRat(floorRat(na));
}

static Rat roundRat(const Rat& a) {
    Mag num = addMag(mulMag(a.p.m, Mag{2}), a.q);
    Mag den = mulMag(a.q, Mag{2});
    Mag R = divExact(num, den);
    return intRat(a.p.neg, R);
}

static string fmtRat(const Rat& r) {
    string s = r.p.neg ? "-" : "";
    s += toStr(r.p.m);
    if (!isOne(r.q)) {
        s += "/";
        s += toStr(r.q);
    }
    return s;
}

static string fmtPlaces(const Rat& r, int K) {
    Mag scale = powMag(Mag{10}, (unsigned)K);
    Mag N = mulMag(r.p.m, scale);
    Mag num = addMag(mulMag(N, Mag{2}), r.q);
    Mag den = mulMag(r.q, Mag{2});
    Mag R = divExact(num, den);
    bool neg = r.p.neg && !R.empty();
    string s = toStr(R);
    if ((int)s.size() < K + 1) s = string(K + 1 - s.size(), '0') + s;
    string out = neg ? "-" : "";
    out += s.substr(0, s.size() - K);
    if (K > 0) out += "." + s.substr(s.size() - K);
    return out;
}

enum TT { T_NUM, T_VAR, T_FUNC, T_OP, T_END };

struct Tok {
    TT t = T_END;
    char op = 0;
    string name;
    bool hasDot = false;
    Rat val;
};

struct Node {
    char kind = 0;   // 'n' number, 'v' var, 'f' func, 'u' neg, 'b' binary
    char op = 0;
    int fn = 0;
    Rat val;
    string name;
    int l = -1, r = -1;
};

static bool isDig(char c) { return c >= '0' && c <= '9'; }
static bool isLet(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static int funcId(const string& s) {
    if (s == "floor") return 0;
    if (s == "ceil") return 1;
    if (s == "round") return 2;
    if (s == "abs") return 3;
    if (s == "num") return 4;
    if (s == "den") return 5;
    return -1;
}

static void tokenize(const string& s, vector<Tok>& out) {
    size_t n = s.size(), i = 0;
    while (i < n) {
        char c = s[i];
        if (c == ' ' || c == '\t') { ++i; continue; }
        if (isDig(c)) {
            size_t j = i;
            while (j < n && isDig(s[j])) j++;
            string ip = s.substr(i, j - i), fp;
            bool hasDot = false;
            if (j < n && s[j] == '.' && j + 1 < n && isDig(s[j + 1])) {
                hasDot = true;
                size_t k = j + 1;
                while (k < n && isDig(s[k])) k++;
                fp = s.substr(j + 1, k - j - 1);
                j = k;
            }
            Tok t;
            t.t = T_NUM;
            t.hasDot = hasDot;
            Mag N = fromDec(ip + fp);
            Mag D = powMag(Mag{10}, (unsigned)fp.size());
            t.val = makeRat(Int{false, N}, D);
            out.push_back(t);
            i = j;
            continue;
        }
        if (isLet(c)) {
            size_t j = i + 1;
            while (j < n && (isLet(s[j]) || isDig(s[j]))) j++;
            string name = s.substr(i, j - i);
            Tok t;
            t.t = funcId(name) >= 0 ? T_FUNC : T_VAR;
            t.name = name;
            out.push_back(t);
            i = j;
            continue;
        }
        if (c == '+' || c == '-' || c == '*' || c == '/' || c == '^' || c == '(' ||
            c == ')' || c == '=' || c == ':') {
            Tok t;
            t.t = T_OP;
            t.op = c;
            out.push_back(t);
            ++i;
            continue;
        }
        throw SynErr();
    }
    Tok e;
    e.t = T_END;
    out.push_back(e);
}

class Parser {
public:
    const vector<Tok>& T;
    vector<Node>& N;
    size_t pos = 0;
    Parser(const vector<Tok>& t, vector<Node>& n) : T(t), N(n) {}
    bool isOp(char c) const { return T[pos].t == T_OP && T[pos].op == c; }
    void expect(char c) {
        if (!isOp(c)) throw SynErr();
        ++pos;
    }
    int push(Node nd) {
        N.push_back(std::move(nd));
        return (int)N.size() - 1;
    }
    int bin(char op, int l, int r) {
        Node nd;
        nd.kind = 'b';
        nd.op = op;
        nd.l = l;
        nd.r = r;
        return push(nd);
    }
    int expr() {
        int l = term();
        while (isOp('+') || isOp('-')) {
            char op = T[pos].op;
            ++pos;
            int r = term();
            l = bin(op, l, r);
        }
        return l;
    }
    int term() {
        int l = factor();
        while (isOp('*') || isOp('/')) {
            char op = T[pos].op;
            ++pos;
            int r = factor();
            l = bin(op, l, r);
        }
        return l;
    }
    int factor() {
        if (isOp('-')) {
            ++pos;
            int c = factor();
            Node nd;
            nd.kind = 'u';
            nd.l = c;
            return push(nd);
        }
        return power();
    }
    int power() {
        int a = atom();
        if (isOp('^')) {
            ++pos;
            int b = factor();
            return bin('^', a, b);
        }
        return a;
    }
    int atom() {
        const Tok& t = T[pos];
        if (t.t == T_NUM) {
            Node nd;
            nd.kind = 'n';
            nd.val = t.val;
            ++pos;
            return push(nd);
        }
        if (t.t == T_VAR) {
            Node nd;
            nd.kind = 'v';
            nd.name = t.name;
            ++pos;
            return push(nd);
        }
        if (t.t == T_FUNC) {
            Node nd;
            nd.kind = 'f';
            nd.fn = funcId(t.name);
            ++pos;
            expect('(');
            int c = expr();
            expect(')');
            nd.l = c;
            return push(nd);
        }
        if (isOp('(')) {
            ++pos;
            int e = expr();
            expect(')');
            return e;
        }
        throw SynErr();
    }
};

struct Stmt {
    bool assign = false;
    string target;
    int root = -1;
    bool hasPlaces = false;
    int places = 0;
};

static Stmt parseStmt(const vector<Tok>& T, vector<Node>& N) {
    Stmt st;
    Parser P(T, N);
    if (T[0].t == T_VAR && T[1].t == T_OP && T[1].op == '=') {
        st.assign = true;
        st.target = T[0].name;
        P.pos = 2;
        st.root = P.expr();
    } else {
        st.root = P.expr();
        if (P.isOp(':')) {
            ++P.pos;
            const Tok& t = T[P.pos];
            if (t.t != T_NUM || t.hasDot) throw SynErr();
            const Mag& m = t.val.p.m;
            if (m.size() > 1 || (m.size() == 1 && m[0] > 100)) throw SynErr();
            st.hasPlaces = true;
            st.places = m.empty() ? 0 : (int)m[0];
            ++P.pos;
        }
    }
    if (T[P.pos].t != T_END) throw SynErr();
    return st;
}

static Rat applyFunc(int fn, const Rat& a) {
    switch (fn) {
        case 0: return floorRat(a);
        case 1: return ceilRat(a);
        case 2: return roundRat(a);
        case 3: { Rat r = a; r.p.neg = false; return r; }
        case 4: return Rat{a.p, Mag{1}};
        case 5: return Rat{Int{false, a.q}, Mag{1}};
    }
    return a;
}

static Rat evalNode(const vector<Node>& N, int idx, map<string, Rat>& vars) {
    const Node& nd = N[idx];
    switch (nd.kind) {
        case 'n':
            return nd.val;
        case 'v': {
            auto it = vars.find(nd.name);
            if (it == vars.end()) throw EvalErr{"undefined variable " + nd.name};
            return it->second;
        }
        case 'u': {
            Rat a = evalNode(N, nd.l, vars);
            return negRat(a);
        }
        case 'f': {
            Rat a = evalNode(N, nd.l, vars);
            return applyFunc(nd.fn, a);
        }
        case 'b': {
            Rat a = evalNode(N, nd.l, vars);
            Rat b = evalNode(N, nd.r, vars);
            switch (nd.op) {
                case '+': return addRat(a, b);
                case '-': return subRat(a, b);
                case '*': return mulRat(a, b);
                case '/':
                    if (b.p.m.empty()) throw EvalErr{"division by zero"};
                    return divRat(a, b);
                case '^': {
                    if (!isOne(b.q)) throw EvalErr{"non-integer exponent"};
                    if (b.p.m.size() > 1 || (b.p.m.size() == 1 && b.p.m[0] > 1000))
                        throw EvalErr{"exponent too large"};
                    int n = b.p.m.empty() ? 0 : (int)b.p.m[0];
                    if (b.p.neg) n = -n;
                    if (a.p.m.empty() && n < 0) throw EvalErr{"division by zero"};
                    return powRat(a, n);
                }
            }
            break;
        }
    }
    return Rat();
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    map<string, Rat> vars;
    string out;
    string line;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        vector<Tok> toks;
        vector<Node> nodes;
        try {
            tokenize(line, toks);
        } catch (SynErr&) {
            out += "ERROR syntax\n";
            continue;
        }
        if (toks.size() == 1) continue;  // blank line
        Stmt st;
        try {
            st = parseStmt(toks, nodes);
        } catch (SynErr&) {
            out += "ERROR syntax\n";
            continue;
        }
        try {
            Rat v = evalNode(nodes, st.root, vars);
            if (st.assign) vars[st.target] = v;
            out += st.hasPlaces ? fmtPlaces(v, st.places) : fmtRat(v);
            out += "\n";
        } catch (EvalErr& e) {
            out += "ERROR " + e.msg + "\n";
        }
    }
    cout << out;
    return 0;
}
```