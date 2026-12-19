// Exact rational calculator (C++20, standard library only).
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

using namespace std;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t i64;
typedef unsigned __int128 u128;
typedef __int128 i128;
typedef vector<u32> Mag;  // little-endian base 2^32, no leading zero limbs

// ---------------------------------------------------------------- magnitudes

static void trim(Mag& a) {
    while (!a.empty() && a.back() == 0) a.pop_back();
}

static int cmpMag(const Mag& a, const Mag& b) {
    if (a.size() != b.size()) return a.size() < b.size() ? -1 : 1;
    for (size_t i = a.size(); i-- > 0;)
        if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
}

static Mag addMag(const Mag& a, const Mag& b) {
    const Mag& x = a.size() >= b.size() ? a : b;
    const Mag& y = a.size() >= b.size() ? b : a;
    Mag r(x.size() + 1);
    u64 c = 0;
    for (size_t i = 0; i < x.size(); i++) {
        c += (u64)x[i] + (i < y.size() ? y[i] : 0);
        r[i] = (u32)c;
        c >>= 32;
    }
    r[x.size()] = (u32)c;
    trim(r);
    return r;
}

// a >= b
static Mag subMag(const Mag& a, const Mag& b) {
    Mag r(a.size());
    i64 br = 0;
    for (size_t i = 0; i < a.size(); i++) {
        i64 t = (i64)a[i] - (i < b.size() ? (i64)b[i] : 0) - br;
        if (t < 0) {
            t += (i64)1 << 32;
            br = 1;
        } else
            br = 0;
        r[i] = (u32)t;
    }
    trim(r);
    return r;
}

static Mag mulMag(const Mag& a, const Mag& b) {
    if (a.empty() || b.empty()) return {};
    Mag r(a.size() + b.size(), 0);
    for (size_t i = 0; i < a.size(); i++) {
        u64 c = 0, ai = a[i];
        if (ai == 0) continue;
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

static void mulSmallAdd(Mag& a, u32 m, u32 add) {
    u64 c = add;
    for (size_t i = 0; i < a.size(); i++) {
        u64 t = (u64)a[i] * m + c;
        a[i] = (u32)t;
        c = t >> 32;
    }
    if (c) a.push_back((u32)c);
    trim(a);
}

static u32 divSmall(Mag& a, u32 d) {
    u64 r = 0;
    for (size_t i = a.size(); i-- > 0;) {
        u64 cur = (r << 32) | a[i];
        a[i] = (u32)(cur / d);
        r = cur % d;
    }
    trim(a);
    return (u32)r;
}

// Knuth algorithm D. b must be nonzero.
static void divmodMag(const Mag& a, const Mag& b, Mag* q, Mag* r) {
    if (cmpMag(a, b) < 0) {
        if (q) q->clear();
        if (r) *r = a;
        return;
    }
    if (b.size() == 1) {
        Mag qq = a;
        u32 rem = divSmall(qq, b[0]);
        if (q) *q = std::move(qq);
        if (r) {
            r->clear();
            if (rem) r->push_back(rem);
        }
        return;
    }
    size_t n = b.size(), m = a.size() - n;
    int s = __builtin_clz(b.back());
    Mag vn(n), un(a.size() + 1);
    if (s) {
        for (size_t i = n - 1; i > 0; i--) vn[i] = (b[i] << s) | (b[i - 1] >> (32 - s));
        vn[0] = b[0] << s;
        un[a.size()] = a.back() >> (32 - s);
        for (size_t i = a.size() - 1; i > 0; i--) un[i] = (a[i] << s) | (a[i - 1] >> (32 - s));
        un[0] = a[0] << s;
    } else {
        for (size_t i = 0; i < n; i++) vn[i] = b[i];
        for (size_t i = 0; i < a.size(); i++) un[i] = a[i];
        un[a.size()] = 0;
    }
    Mag qq(m + 1);
    const u64 B = (u64)1 << 32;
    for (size_t jj = m + 1; jj-- > 0;) {
        size_t j = jj;
        u64 num = ((u64)un[j + n] << 32) | un[j + n - 1];
        u64 qhat = num / vn[n - 1], rhat = num % vn[n - 1];
        while (qhat >= B || qhat * vn[n - 2] > ((rhat << 32) | un[j + n - 2])) {
            qhat--;
            rhat += vn[n - 1];
            if (rhat >= B) break;
        }
        i64 k = 0, t;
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
            un[j + n] = (u32)((u64)un[j + n] + c);
        }
        qq[j] = (u32)qhat;
    }
    if (q) {
        trim(qq);
        *q = std::move(qq);
    }
    if (r) {
        Mag rr(n);
        if (s) {
            for (size_t i = 0; i + 1 < n; i++) rr[i] = (un[i] >> s) | (un[i + 1] << (32 - s));
            rr[n - 1] = un[n - 1] >> s;
        } else {
            for (size_t i = 0; i < n; i++) rr[i] = un[i];
        }
        trim(rr);
        *r = std::move(rr);
    }
}

static int bitlen(const Mag& a) {
    return a.empty() ? 0 : (int)(a.size() - 1) * 32 + 32 - __builtin_clz(a.back());
}

// floor(a / 2^k), assumed < 2^64
static u64 extractBits(const Mag& a, int k) {
    size_t idx = (size_t)k / 32;
    int off = k % 32;
    u128 w = 0;
    for (int t = 2; t >= 0; t--) {
        size_t ii = idx + t;
        w <<= 32;
        if (ii < a.size()) w |= a[ii];
    }
    return (u64)(w >> off);
}

// A*u + B*v, known to be nonnegative and <= u
static Mag lincomb(const Mag& u, const Mag& v, i64 A, i64 B) {
    Mag r(u.size());
    i128 c = 0;
    for (size_t i = 0; i < u.size(); i++) {
        c += (i128)A * u[i] + (i128)B * (i < v.size() ? v[i] : 0);
        r[i] = (u32)(u64)c;
        c >>= 32;
    }
    trim(r);
    return r;
}

static Mag fromU64(u64 x) {
    Mag r;
    while (x) {
        r.push_back((u32)x);
        x >>= 32;
    }
    return r;
}

// Lehmer's gcd (Knuth 4.5.2 algorithm L) with 62-bit leading parts.
static Mag gcdMag(Mag u, Mag v) {
    if (cmpMag(u, v) < 0) swap(u, v);
    while (true) {
        if (v.empty()) return u;
        if (v.size() <= 2) {
            u64 vv = v[0] | (v.size() > 1 ? (u64)v[1] << 32 : 0);
            u64 rr = 0;
            for (size_t i = u.size(); i-- > 0;) rr = (u64)((((u128)rr << 32) | u[i]) % vv);
            u64 a = vv, b = rr;
            while (b) {
                u64 t = a % b;
                a = b;
                b = t;
            }
            return fromU64(a);
        }
        int k = bitlen(u) - 62;
        i64 uh = (i64)extractBits(u, k), vh = (i64)extractBits(v, k);
        i64 A = 1, B = 0, C = 0, D = 1;
        while (true) {
            i64 d1 = vh + C, d2 = vh + D;
            if (d1 <= 0 || d2 <= 0) break;
            i64 n1 = uh + A, n2 = uh + B;
            if (n1 < 0 || n2 < 0) break;
            i64 q = n1 / d1;
            if (q != n2 / d2) break;
            i128 T = (i128)A - (i128)q * C;
            A = C;
            C = (i64)T;
            T = (i128)B - (i128)q * D;
            B = D;
            D = (i64)T;
            T = (i128)uh - (i128)q * vh;
            uh = vh;
            vh = (i64)T;
        }
        if (B == 0) {
            Mag r;
            divmodMag(u, v, nullptr, &r);
            u = std::move(v);
            v = std::move(r);
        } else {
            Mag t = lincomb(u, v, A, B), w = lincomb(u, v, C, D);
            u = std::move(t);
            v = std::move(w);
        }
    }
}

static string toDec(Mag a) {
    if (a.empty()) return "0";
    vector<u32> chunks;
    while (!a.empty()) chunks.push_back(divSmall(a, 1000000000u));
    string s = to_string(chunks.back());
    char buf[16];
    for (size_t i = chunks.size() - 1; i-- > 0;) {
        snprintf(buf, sizeof buf, "%09u", chunks[i]);
        s += buf;
    }
    return s;
}

static Mag fromDec(const string& s) {
    Mag r;
    for (char c : s) mulSmallAdd(r, 10, (u32)(c - '0'));
    return r;
}

static Mag pow10Mag(int k) {
    Mag r{1};
    for (int i = 0; i < k; i++) mulSmallAdd(r, 10, 0);
    return r;
}

// ---------------------------------------------------------------- rationals

struct Rat {
    bool neg = false;
    Mag n;      // numerator magnitude
    Mag d{1};   // denominator > 0
};

static Rat makeRat(bool neg, Mag n, Mag d) {
    Rat r;
    if (n.empty()) {
        r.neg = false;
        r.d = Mag{1};
        return r;
    }
    Mag g = gcdMag(n, d);
    if (!(g.size() == 1 && g[0] == 1)) {
        Mag nn, dd;
        divmodMag(n, g, &nn, nullptr);
        divmodMag(d, g, &dd, nullptr);
        n = std::move(nn);
        d = std::move(dd);
    }
    r.neg = neg;
    r.n = std::move(n);
    r.d = std::move(d);
    return r;
}

static Rat intRat(bool neg, Mag n) {
    Rat r;
    r.n = std::move(n);
    r.neg = r.n.empty() ? false : neg;
    return r;
}

static Rat addRat(const Rat& a, const Rat& b, bool negateB) {
    bool bneg = b.n.empty() ? false : (b.neg ^ negateB);
    Mag x = mulMag(a.n, b.d), y = mulMag(b.n, a.d), den = mulMag(a.d, b.d);
    if (a.neg == bneg) return makeRat(a.neg, addMag(x, y), std::move(den));
    int c = cmpMag(x, y);
    if (c == 0) return Rat();
    if (c > 0) return makeRat(a.neg, subMag(x, y), std::move(den));
    return makeRat(bneg, subMag(y, x), std::move(den));
}

static Rat mulRat(const Rat& a, const Rat& b) {
    return makeRat(a.neg != b.neg, mulMag(a.n, b.n), mulMag(a.d, b.d));
}

struct EvalErr {
    string msg;
};

static Rat divRat(const Rat& a, const Rat& b) {
    if (b.n.empty()) throw EvalErr{"division by zero"};
    return makeRat(a.neg != b.neg, mulMag(a.n, b.d), mulMag(a.d, b.n));
}

static Mag powMag(const Mag& base, u32 e) {
    Mag result{1}, b = base;
    while (e) {
        if (e & 1) result = mulMag(result, b);
        e >>= 1;
        if (e) b = mulMag(b, b);
    }
    return result;
}

static Rat powRat(const Rat& a, const Rat& b) {
    if (!(b.d.size() == 1 && b.d[0] == 1)) throw EvalErr{"non-integer exponent"};
    if (b.n.size() > 1 || (b.n.size() == 1 && b.n[0] > 1000)) throw EvalErr{"exponent too large"};
    u32 e = b.n.empty() ? 0 : b.n[0];
    if (e == 0) return intRat(false, Mag{1});
    if (b.neg && a.n.empty()) throw EvalErr{"division by zero"};
    Rat r;
    Mag pn = powMag(a.n, e), pd = powMag(a.d, e);
    r.neg = a.neg && (e & 1);
    if (b.neg) {
        r.n = std::move(pd);
        r.d = std::move(pn);
    } else {
        r.n = std::move(pn);
        r.d = std::move(pd);
    }
    return r;
}

static bool isOne(const Mag& m) { return m.size() == 1 && m[0] == 1; }

static Rat floorRat(const Rat& a) {
    Mag q, r;
    divmodMag(a.n, a.d, &q, &r);
    if (a.neg && !r.empty()) q = addMag(q, Mag{1});
    return intRat(a.neg, std::move(q));
}

static Rat ceilRat(const Rat& a) {
    Mag q, r;
    divmodMag(a.n, a.d, &q, &r);
    if (!a.neg && !r.empty()) q = addMag(q, Mag{1});
    return intRat(a.neg, std::move(q));
}

// round(|n|/d) half up on magnitude
static Mag roundMag(const Mag& n, const Mag& d) {
    Mag twoN = addMag(n, n), twoD = addMag(d, d);
    Mag q;
    divmodMag(addMag(twoN, d), twoD, &q, nullptr);
    return q;
}

static Rat roundRat(const Rat& a) {
    if (isOne(a.d)) return a;
    return intRat(a.neg, roundMag(a.n, a.d));
}

static string fmtRat(const Rat& a) {
    string s;
    if (a.neg) s += '-';
    s += toDec(a.n);
    if (!isOne(a.d)) {
        s += '/';
        s += toDec(a.d);
    }
    return s;
}

static string fmtPlaces(const Rat& a, int K) {
    Mag N = mulMag(a.n, pow10Mag(K));
    Mag r = roundMag(N, a.d);
    string digits = toDec(r);
    string s;
    if (a.neg && !r.empty()) s += '-';
    if (K == 0) return s + digits;
    if ((int)digits.size() < K + 1) digits = string(K + 1 - digits.size(), '0') + digits;
    s += digits.substr(0, digits.size() - K);
    s += '.';
    s += digits.substr(digits.size() - K);
    return s;
}

// ---------------------------------------------------------------- lexer / parser

enum TokKind { T_NUM, T_NAME, T_OP, T_END };
struct Tok {
    TokKind kind;
    string text;  // NAME text, or NUM integer digits
    string frac;  // NUM fractional digits
    bool dot = false;
    char op = 0;
};

struct SyntaxErr {};

static bool isFuncName(const string& s) {
    return s == "floor" || s == "ceil" || s == "round" || s == "abs" || s == "num" || s == "den";
}

static bool isLetter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
static bool isDigit(char c) { return c >= '0' && c <= '9'; }

static vector<Tok> lex(const string& line) {
    vector<Tok> toks;
    size_t i = 0, n = line.size();
    while (i < n) {
        char c = line[i];
        if (c == ' ' || c == '\t') {
            i++;
            continue;
        }
        if (isDigit(c)) {
            Tok t;
            t.kind = T_NUM;
            size_t j = i;
            while (j < n && isDigit(line[j])) j++;
            t.text = line.substr(i, j - i);
            if (j + 1 < n && line[j] == '.' && isDigit(line[j + 1])) {
                size_t k = j + 1;
                while (k < n && isDigit(line[k])) k++;
                t.dot = true;
                t.frac = line.substr(j + 1, k - j - 1);
                j = k;
            }
            toks.push_back(t);
            i = j;
            continue;
        }
        if (isLetter(c) || c == '_') {
            size_t j = i;
            while (j < n && (isLetter(line[j]) || isDigit(line[j]) || line[j] == '_')) j++;
            Tok t;
            t.kind = T_NAME;
            t.text = line.substr(i, j - i);
            toks.push_back(t);
            i = j;
            continue;
        }
        switch (c) {
            case '+': case '-': case '*': case '/': case '^': case '(': case ')': case '=': case ':': {
                Tok t;
                t.kind = T_OP;
                t.op = c;
                toks.push_back(t);
                i++;
                continue;
            }
            default:
                throw SyntaxErr{};
        }
    }
    Tok e;
    e.kind = T_END;
    toks.push_back(e);
    return toks;
}

enum NodeKind { N_NUM, N_VAR, N_NEG, N_BIN, N_FUNC };
struct Node {
    NodeKind kind;
    char op = 0;
    Rat val;
    string name;
    int l = -1, r = -1;
};

struct Parser {
    const vector<Tok>& t;
    size_t p = 0;
    vector<Node> nodes;
    explicit Parser(const vector<Tok>& toks) : t(toks) {}

    bool isOp(char c) const { return t[p].kind == T_OP && t[p].op == c; }
    void expectOp(char c) {
        if (!isOp(c)) throw SyntaxErr{};
        p++;
    }
    int add(Node nd) {
        nodes.push_back(std::move(nd));
        return (int)nodes.size() - 1;
    }

    int expr() {
        int l = term();
        while (isOp('+') || isOp('-')) {
            char op = t[p].op;
            p++;
            int r = term();
            Node nd;
            nd.kind = N_BIN;
            nd.op = op;
            nd.l = l;
            nd.r = r;
            l = add(std::move(nd));
        }
        return l;
    }
    int term() {
        int l = factor();
        while (isOp('*') || isOp('/')) {
            char op = t[p].op;
            p++;
            int r = factor();
            Node nd;
            nd.kind = N_BIN;
            nd.op = op;
            nd.l = l;
            nd.r = r;
            l = add(std::move(nd));
        }
        return l;
    }
    int factor() {
        if (isOp('-')) {
            p++;
            int c = factor();
            Node nd;
            nd.kind = N_NEG;
            nd.l = c;
            return add(std::move(nd));
        }
        return power();
    }
    int power() {
        int base = atom();
        if (isOp('^')) {
            p++;
            int e = factor();
            Node nd;
            nd.kind = N_BIN;
            nd.op = '^';
            nd.l = base;
            nd.r = e;
            return add(std::move(nd));
        }
        return base;
    }
    int atom() {
        const Tok& tk = t[p];
        if (tk.kind == T_NUM) {
            p++;
            Node nd;
            nd.kind = N_NUM;
            Mag num = fromDec(tk.text + tk.frac);
            nd.val = makeRat(false, std::move(num), pow10Mag((int)tk.frac.size()));
            return add(std::move(nd));
        }
        if (tk.kind == T_NAME) {
            if (isFuncName(tk.text)) {
                string fname = tk.text;
                p++;
                expectOp('(');
                int a = expr();
                expectOp(')');
                Node nd;
                nd.kind = N_FUNC;
                nd.name = fname;
                nd.l = a;
                return add(std::move(nd));
            }
            p++;
            Node nd;
            nd.kind = N_VAR;
            nd.name = tk.text;
            return add(std::move(nd));
        }
        if (isOp('(')) {
            p++;
            int e = expr();
            expectOp(')');
            return e;
        }
        throw SyntaxErr{};
    }
};

static unordered_map<string, Rat> vars;

static Rat eval(const vector<Node>& nodes, int id) {
    const Node& nd = nodes[id];
    switch (nd.kind) {
        case N_NUM:
            return nd.val;
        case N_VAR: {
            auto it = vars.find(nd.name);
            if (it == vars.end()) throw EvalErr{"undefined variable " + nd.name};
            return it->second;
        }
        case N_NEG: {
            Rat v = eval(nodes, nd.l);
            if (!v.n.empty()) v.neg = !v.neg;
            return v;
        }
        case N_BIN: {
            Rat a = eval(nodes, nd.l);
            Rat b = eval(nodes, nd.r);
            switch (nd.op) {
                case '+': return addRat(a, b, false);
                case '-': return addRat(a, b, true);
                case '*': return mulRat(a, b);
                case '/': return divRat(a, b);
                default: return powRat(a, b);
            }
        }
        case N_FUNC: {
            Rat a = eval(nodes, nd.l);
            const string& f = nd.name;
            if (f == "floor") return floorRat(a);
            if (f == "ceil") return ceilRat(a);
            if (f == "round") return roundRat(a);
            if (f == "abs") {
                a.neg = false;
                return a;
            }
            if (f == "num") return intRat(a.neg, a.n);
            return intRat(false, a.d);  // den
        }
    }
    return Rat();
}

static string processLine(const string& line) {
    vector<Tok> toks;
    try {
        toks = lex(line);
    } catch (SyntaxErr&) {
        return "ERROR syntax";
    }
    if (toks.size() == 1) return "";  // blank
    Parser ps(toks);
    bool assign = false;
    string var;
    int root = -1, places = -1;
    try {
        if (toks[0].kind == T_NAME && !isFuncName(toks[0].text) && toks[1].kind == T_OP && toks[1].op == '=') {
            assign = true;
            var = toks[0].text;
            ps.p = 2;
            root = ps.expr();
            if (ps.t[ps.p].kind != T_END) throw SyntaxErr{};
        } else {
            root = ps.expr();
            if (ps.isOp(':')) {
                ps.p++;
                const Tok& pt = ps.t[ps.p];
                if (pt.kind != T_NUM || pt.dot) throw SyntaxErr{};
                size_t z = 0;
                while (z < pt.text.size() && pt.text[z] == '0') z++;
                string sig = pt.text.substr(z);
                if (sig.size() > 3) throw SyntaxErr{};
                int v = sig.empty() ? 0 : stoi(sig);
                if (v > 100) throw SyntaxErr{};
                places = v;
                ps.p++;
            }
            if (ps.t[ps.p].kind != T_END) throw SyntaxErr{};
        }
    } catch (SyntaxErr&) {
        return "ERROR syntax";
    }
    try {
        Rat v = eval(ps.nodes, root);
        if (assign) {
            string s = fmtRat(v);
            vars[var] = std::move(v);
            return s;
        }
        if (places >= 0) return fmtPlaces(v, places);
        return fmtRat(v);
    } catch (EvalErr& e) {
        return "ERROR " + e.msg;
    }
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line, out;
    while (getline(cin, line)) {
        bool blank = true;
        for (char c : line)
            if (c != ' ' && c != '\t') {
                blank = false;
                break;
            }
        if (blank) continue;
        out += processLine(line);
        out += '\n';
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
