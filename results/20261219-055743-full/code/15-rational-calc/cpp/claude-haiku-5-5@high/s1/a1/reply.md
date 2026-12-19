```cpp
#include <bits/stdc++.h>
using namespace std;

typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t i64;
typedef vector<u32> BU;

struct SynErr {};
struct EvalErr { string msg; };

static void trim(BU& a) { while (!a.empty() && a.back() == 0) a.pop_back(); }

static int cmpBU(const BU& a, const BU& b) {
    if (a.size() != b.size()) return a.size() < b.size() ? -1 : 1;
    for (size_t i = a.size(); i-- > 0;)
        if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
}

static BU addBU(const BU& a, const BU& b) {
    const BU& x = a.size() >= b.size() ? a : b;
    const BU& y = a.size() >= b.size() ? b : a;
    BU r(x.size() + 1);
    u64 c = 0;
    for (size_t i = 0; i < x.size(); i++) {
        u64 yi = i < y.size() ? (u64)y[i] : 0;
        u64 s = (u64)x[i] + yi + c;
        r[i] = (u32)s;
        c = s >> 32;
    }
    r[x.size()] = (u32)c;
    trim(r);
    return r;
}

static BU subBU(const BU& a, const BU& b) {  // requires a >= b
    BU r(a.size());
    u64 borrow = 0;
    for (size_t i = 0; i < a.size(); i++) {
        u64 bi = i < b.size() ? (u64)b[i] : 0;
        u64 t = (u64)a[i] - bi - borrow;
        r[i] = (u32)t;
        borrow = (t >> 32) ? 1 : 0;
    }
    trim(r);
    return r;
}

static BU mulBU(const BU& a, const BU& b) {
    if (a.empty() || b.empty()) return BU();
    BU r(a.size() + b.size(), 0);
    for (size_t i = 0; i < a.size(); i++) {
        u64 c = 0;
        u64 ai = a[i];
        for (size_t j = 0; j < b.size(); j++) {
            u64 t = ai * b[j] + r[i + j] + c;
            r[i + j] = (u32)t;
            c = t >> 32;
        }
        r[i + b.size()] = (u32)c;
    }
    trim(r);
    return r;
}

static BU mulSmall(const BU& a, u32 m) {
    BU r(a.size() + 1, 0);
    u64 c = 0;
    for (size_t i = 0; i < a.size(); i++) {
        u64 t = (u64)a[i] * m + c;
        r[i] = (u32)t;
        c = t >> 32;
    }
    r[a.size()] = (u32)c;
    trim(r);
    return r;
}

static pair<BU, u32> divSmall(const BU& a, u32 d) {
    BU q(a.size(), 0);
    u64 r = 0;
    for (size_t i = a.size(); i-- > 0;) {
        u64 cur = (r << 32) | a[i];
        q[i] = (u32)(cur / d);
        r = cur % d;
    }
    trim(q);
    return {q, (u32)r};
}

// b must be nonzero
static pair<BU, BU> divmodBU(const BU& a, const BU& b) {
    if (cmpBU(a, b) < 0) return {BU(), a};
    if (b.size() == 1) {
        auto qr = divSmall(a, b[0]);
        BU rb;
        if (qr.second) rb.push_back(qr.second);
        return {qr.first, rb};
    }
    size_t n = b.size(), M = a.size(), m = M - n;
    int s = __builtin_clz(b[n - 1]);
    BU vn(n), un(M + 1);
    if (s > 0) {
        for (size_t i = n - 1; i > 0; i--) vn[i] = (b[i] << s) | (b[i - 1] >> (32 - s));
        vn[0] = b[0] << s;
        un[M] = a[M - 1] >> (32 - s);
        for (size_t i = M - 1; i > 0; i--) un[i] = (a[i] << s) | (a[i - 1] >> (32 - s));
        un[0] = a[0] << s;
    } else {
        for (size_t i = 0; i < n; i++) vn[i] = b[i];
        for (size_t i = 0; i < M; i++) un[i] = a[i];
        un[M] = 0;
    }
    BU q(m + 1, 0);
    const u64 B = 1ULL << 32;
    for (size_t j = m + 1; j-- > 0;) {
        u64 num = ((u64)un[j + n] << 32) | un[j + n - 1];
        u64 qhat = num / vn[n - 1];
        u64 rhat = num % vn[n - 1];
        while (true) {
            if (qhat >= B || qhat * vn[n - 2] > ((rhat << 32) | un[j + n - 2])) {
                qhat--;
                rhat += vn[n - 1];
                if (rhat < B) continue;
            }
            break;
        }
        i64 k = 0, t = 0;
        for (size_t i = 0; i < n; i++) {
            u64 p = qhat * vn[i];
            t = (i64)un[i + j] - k - (i64)(p & 0xFFFFFFFFULL);
            un[i + j] = (u32)t;
            k = (i64)(p >> 32) - (t >> 32);
        }
        t = (i64)un[j + n] - k;
        un[j + n] = (u32)t;
        if (t < 0) {
            qhat--;
            u64 c = 0;
            for (size_t i = 0; i < n; i++) {
                u64 s2 = (u64)un[i + j] + vn[i] + c;
                un[i + j] = (u32)s2;
                c = s2 >> 32;
            }
            un[j + n] = (u32)(un[j + n] + c);
        }
        q[j] = (u32)qhat;
    }
    BU r(n);
    if (s > 0) {
        for (size_t i = 0; i + 1 < n; i++) r[i] = (un[i] >> s) | (un[i + 1] << (32 - s));
        r[n - 1] = un[n - 1] >> s;
    } else {
        for (size_t i = 0; i < n; i++) r[i] = un[i];
    }
    trim(q);
    trim(r);
    return {q, r};
}

static u64 to64(const BU& a) {
    u64 r = 0;
    if (a.size() > 0) r = a[0];
    if (a.size() > 1) r |= (u64)a[1] << 32;
    return r;
}

static BU from64(u64 x) {
    BU r;
    if (x) {
        r.push_back((u32)x);
        if (x >> 32) r.push_back((u32)(x >> 32));
    }
    return r;
}

static BU gcdBU(BU a, BU b) {
    while (!b.empty()) {
        if (a.size() <= 2 && b.size() <= 2) {
            u64 x = to64(a), y = to64(b);
            while (y) {
                u64 t = x % y;
                x = y;
                y = t;
            }
            return from64(x);
        }
        BU r = divmodBU(a, b).second;
        a = std::move(b);
        b = std::move(r);
    }
    return a;
}

static string toDec(BU a) {
    if (a.empty()) return "0";
    vector<u32> ch;
    while (!a.empty()) {
        auto qr = divSmall(a, 1000000000u);
        ch.push_back(qr.second);
        a = std::move(qr.first);
    }
    string s = to_string(ch.back());
    for (size_t i = ch.size() - 1; i-- > 0;) {
        char buf[16];
        snprintf(buf, sizeof buf, "%09u", (unsigned)ch[i]);
        s += buf;
    }
    return s;
}

static BU fromDecStr(const string& s) {
    BU r;
    for (char c : s) {
        r = mulSmall(r, 10);
        BU t;
        if (c - '0') t.push_back((u32)(c - '0'));
        r = addBU(r, t);
    }
    return r;
}

static BU pow10BU(int k) {
    BU r{1};
    for (int i = 0; i < k; i++) r = mulSmall(r, 10);
    return r;
}

static BU powBU(BU b, u32 k) {
    BU r{1};
    while (k) {
        if (k & 1) r = mulBU(r, b);
        k >>= 1;
        if (k) b = mulBU(b, b);
    }
    return r;
}

// ---------- signed integers and rationals ----------
struct Z {
    bool neg = false;
    BU m;
};

struct Rat {
    Z n;
    BU d;  // always > 0
};

static Rat makeRat(Z n, BU d) {
    if (n.m.empty()) {
        Rat r;
        r.n.neg = false;
        r.d = BU{1};
        return r;
    }
    if (!(d.size() == 1 && d[0] == 1)) {
        BU g = gcdBU(n.m, d);
        if (!(g.size() == 1 && g[0] == 1)) {
            n.m = divmodBU(n.m, g).first;
            d = divmodBU(d, g).first;
        }
    }
    Rat r;
    r.n = n;
    r.d = d;
    return r;
}

static Rat intRat(bool neg, BU m) {
    Rat r;
    r.n.neg = neg && !m.empty();
    r.n.m = std::move(m);
    r.d = BU{1};
    return r;
}

static Z addZ(const Z& a, const Z& b) {
    Z r;
    if (a.neg == b.neg) {
        r.neg = a.neg;
        r.m = addBU(a.m, b.m);
        if (r.m.empty()) r.neg = false;
        return r;
    }
    int c = cmpBU(a.m, b.m);
    if (c == 0) return r;
    if (c > 0) {
        r.neg = a.neg;
        r.m = subBU(a.m, b.m);
    } else {
        r.neg = b.neg;
        r.m = subBU(b.m, a.m);
    }
    return r;
}

static Z mulZ(const Z& a, const Z& b) {
    Z r;
    r.m = mulBU(a.m, b.m);
    r.neg = !r.m.empty() && (a.neg != b.neg);
    return r;
}

static Rat addR(const Rat& x, const Rat& y) {
    if (x.d == y.d) return makeRat(addZ(x.n, y.n), x.d);
    Z p = mulZ(x.n, Z{false, y.d});
    Z q = mulZ(y.n, Z{false, x.d});
    return makeRat(addZ(p, q), mulBU(x.d, y.d));
}

static Rat subR(const Rat& x, const Rat& y) {
    Rat ny = y;
    if (!ny.n.m.empty()) ny.n.neg = !ny.n.neg;
    return addR(x, ny);
}

static Rat mulR(const Rat& x, const Rat& y) {
    return makeRat(mulZ(x.n, y.n), mulBU(x.d, y.d));
}

static Rat divR(const Rat& x, const Rat& y) {  // y nonzero
    Z numer = mulZ(x.n, Z{y.n.neg, y.d});
    BU den = mulBU(x.d, y.n.m);
    return makeRat(numer, den);
}

static Rat floorR(const Rat& a) {
    auto qr = divmodBU(a.n.m, a.d);
    if (!a.n.neg) return intRat(false, qr.first);
    if (qr.second.empty()) return intRat(true, qr.first);
    return intRat(true, addBU(qr.first, BU{1}));
}

static Rat ceilR(const Rat& a) {
    auto qr = divmodBU(a.n.m, a.d);
    if (a.n.neg) return intRat(true, qr.first);
    if (qr.second.empty()) return intRat(false, qr.first);
    return intRat(false, addBU(qr.first, BU{1}));
}

static Rat roundR(const Rat& a) {
    BU numer = addBU(mulSmall(a.n.m, 2), a.d);
    BU den2 = mulSmall(a.d, 2);
    BU mag = divmodBU(numer, den2).first;
    return intRat(a.n.neg, mag);
}

static Rat powR(const Rat& x, const Rat& y) {
    if (!(y.d.size() == 1 && y.d[0] == 1)) throw EvalErr{"non-integer exponent"};
    if (y.n.m.size() > 1 || (y.n.m.size() == 1 && y.n.m[0] > 1000))
        throw EvalErr{"exponent too large"};
    u32 k = y.n.m.empty() ? 0 : y.n.m[0];
    if (x.n.m.empty() && y.n.neg) throw EvalErr{"division by zero"};
    BU pn = powBU(x.n.m, k);
    BU pd = powBU(x.d, k);
    bool s = x.n.neg && (k & 1);
    Rat r;
    if (!y.n.neg) {
        r.n.neg = s && !pn.empty();
        r.n.m = std::move(pn);
        r.d = std::move(pd);
    } else {
        r.n.neg = s;
        r.n.m = std::move(pd);
        r.d = std::move(pn);
    }
    return r;
}

static string fmtRat(const Rat& a) {
    string s = (a.n.neg ? "-" : "") + toDec(a.n.m);
    if (a.d.size() == 1 && a.d[0] == 1) return s;
    return s + "/" + toDec(a.d);
}

static string formatPlaces(const Rat& a, int K) {
    BU P = pow10BU(K);
    BU numer = addBU(mulBU(mulSmall(a.n.m, 2), P), a.d);
    BU den2 = mulSmall(a.d, 2);
    BU M = divmodBU(numer, den2).first;
    bool neg = a.n.neg && !M.empty();
    string s = toDec(M);
    if ((int)s.size() < K + 1) s = string(K + 1 - s.size(), '0') + s;
    string ip = s.substr(0, s.size() - K);
    string fp = s.substr(s.size() - K);
    size_t p = 0;
    while (p + 1 < ip.size() && ip[p] == '0') p++;
    ip = ip.substr(p);
    string out = (neg ? "-" : "") + ip;
    if (K > 0) out += "." + fp;
    return out;
}

// ---------- lexer ----------
struct Tok {
    int t;  // 0 NUM, 1 NAME, 2 OP, 3 END
    string s;
    bool dot;
    int fl;
};

static bool isDig(char c) { return c >= '0' && c <= '9'; }
static bool isAlpha(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }

static vector<Tok> lex(const string& line) {
    vector<Tok> v;
    size_t i = 0, n = line.size();
    const string ops = "+-*/^()=:";
    while (i < n) {
        char c = line[i];
        if (c == ' ' || c == '\t') {
            i++;
            continue;
        }
        if (isDig(c)) {
            size_t st = i;
            while (i < n && isDig(line[i])) i++;
            string digs = line.substr(st, i - st);
            int fl = 0;
            if (i + 1 < n && line[i] == '.' && isDig(line[i + 1])) {
                i++;
                size_t fs = i;
                while (i < n && isDig(line[i])) i++;
                fl = (int)(i - fs);
                digs += line.substr(fs, fl);
            }
            v.push_back({0, digs, fl > 0, fl});
        } else if (isAlpha(c) || c == '_') {
            size_t st = i;
            while (i < n && (isAlpha(line[i]) || isDig(line[i]) || line[i] == '_')) i++;
            v.push_back({1, line.substr(st, i - st), false, 0});
        } else if (c != '\0' && ops.find(c) != string::npos) {
            v.push_back({2, string(1, c), false, 0});
            i++;
        } else {
            throw SynErr();
        }
    }
    v.push_back({3, "", false, 0});
    return v;
}

static int funcIndex(const string& s) {
    if (s == "floor") return 0;
    if (s == "ceil") return 1;
    if (s == "round") return 2;
    if (s == "abs") return 3;
    if (s == "num") return 4;
    if (s == "den") return 5;
    return -1;
}

// ---------- AST ----------
enum { K_CONST, K_VAR, K_FUNC, K_NEG, K_ADD, K_SUB, K_MUL, K_DIV, K_POW };

struct Node;
typedef unique_ptr<Node> NP;

struct Node {
    int kind = 0;
    Rat val;
    string name;
    int fn = -1;
    NP a, b;
};

static NP mk(int kind, NP a = nullptr, NP b = nullptr) {
    NP r(new Node());
    r->kind = kind;
    r->a = std::move(a);
    r->b = std::move(b);
    return r;
}

static Rat numVal(const Tok& k) {
    BU v = fromDecStr(k.s);
    if (k.fl == 0) return intRat(false, v);
    return makeRat(Z{false, v}, pow10BU(k.fl));
}

struct Parser {
    vector<Tok> t;
    size_t p = 0;

    bool isOp(char c) const { return t[p].t == 2 && t[p].s[0] == c; }
    void expectOp(char c) {
        if (!isOp(c)) throw SynErr();
        p++;
    }

    NP expr() {
        NP l = term();
        while (isOp('+') || isOp('-')) {
            bool plus = isOp('+');
            p++;
            NP r = term();
            l = mk(plus ? K_ADD : K_SUB, std::move(l), std::move(r));
        }
        return l;
    }

    NP term() {
        NP l = factor();
        while (isOp('*') || isOp('/')) {
            bool mul = isOp('*');
            p++;
            NP r = factor();
            l = mk(mul ? K_MUL : K_DIV, std::move(l), std::move(r));
        }
        return l;
    }

    NP factor() {
        if (isOp('-')) {
            p++;
            NP a = factor();
            return mk(K_NEG, std::move(a));
        }
        return power();
    }

    NP power() {
        NP a = atom();
        if (isOp('^')) {
            p++;
            NP b = factor();
            return mk(K_POW, std::move(a), std::move(b));
        }
        return a;
    }

    NP atom() {
        const Tok& k = t[p];
        if (k.t == 0) {
            p++;
            NP r = mk(K_CONST);
            r->val = numVal(k);
            return r;
        }
        if (k.t == 1) {
            int f = funcIndex(k.s);
            if (f >= 0) {
                p++;
                expectOp('(');
                NP e = expr();
                expectOp(')');
                NP r = mk(K_FUNC, std::move(e));
                r->fn = f;
                return r;
            }
            p++;
            NP r = mk(K_VAR);
            r->name = k.s;
            return r;
        }
        if (isOp('(')) {
            p++;
            NP e = expr();
            expectOp(')');
            return e;
        }
        throw SynErr();
    }
};

static map<string, Rat> vars;

static Rat eval(const Node* n) {
    switch (n->kind) {
        case K_CONST:
            return n->val;
        case K_VAR: {
            auto it = vars.find(n->name);
            if (it == vars.end()) throw EvalErr{"undefined variable " + n->name};
            return it->second;
        }
        case K_FUNC: {
            Rat a = eval(n->a.get());
            switch (n->fn) {
                case 0: return floorR(a);
                case 1: return ceilR(a);
                case 2: return roundR(a);
                case 3: a.n.neg = false; return a;
                case 4: return intRat(a.n.neg, a.n.m);
                default: return intRat(false, a.d);
            }
        }
        case K_NEG: {
            Rat a = eval(n->a.get());
            if (!a.n.m.empty()) a.n.neg = !a.n.neg;
            return a;
        }
        case K_ADD: {
            Rat x = eval(n->a.get());
            Rat y = eval(n->b.get());
            return addR(x, y);
        }
        case K_SUB: {
            Rat x = eval(n->a.get());
            Rat y = eval(n->b.get());
            return subR(x, y);
        }
        case K_MUL: {
            Rat x = eval(n->a.get());
            Rat y = eval(n->b.get());
            return mulR(x, y);
        }
        case K_DIV: {
            Rat x = eval(n->a.get());
            Rat y = eval(n->b.get());
            if (y.n.m.empty()) throw EvalErr{"division by zero"};
            return divR(x, y);
        }
        case K_POW: {
            Rat x = eval(n->a.get());
            Rat y = eval(n->b.get());
            return powR(x, y);
        }
    }
    return Rat();
}

static string processLine(const string& line) {
    Parser P;
    int kind = 0;
    string var;
    NP root;
    int places = 0;
    try {
        P.t = lex(line);
        if (P.t[0].t == 3) return "";
        if (P.t[0].t == 1 && funcIndex(P.t[0].s) < 0 && P.t[1].t == 2 && P.t[1].s == "=") {
            kind = 1;
            var = P.t[0].s;
            P.p = 2;
            root = P.expr();
        } else {
            root = P.expr();
            if (P.isOp(':')) {
                P.p++;
                const Tok& k = P.t[P.p];
                if (k.t != 0 || k.dot) throw SynErr();
                BU v = fromDecStr(k.s);
                if (cmpBU(v, BU{100}) > 0) throw SynErr();
                places = v.empty() ? 0 : (int)v[0];
                kind = 2;
                P.p++;
            }
        }
        if (P.t[P.p].t != 3) throw SynErr();
    } catch (SynErr&) {
        return "ERROR syntax\n";
    }
    try {
        Rat v = eval(root.get());
        if (kind == 1) vars[var] = v;
        if (kind == 2) return formatPlaces(v, places) + "\n";
        return fmtRat(v) + "\n";
    } catch (EvalErr& e) {
        return "ERROR " + e.msg + "\n";
    }
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line, out;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        out += processLine(line);
    }
    cout << out;
    return 0;
}
```