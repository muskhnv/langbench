## Approach

The program has four parts:

1. **Big integers.** Sign-magnitude, base 10^9 limbs. Multiplication is schoolbook. Division is Knuth's Algorithm D, with the normalisation and quotient-correction steps adapted to base 10^9. GCD is plain Euclid on top of that division, which is quadratic overall for the sizes in the spec.

2. **Rationals.** Every value is `p/q` with `q > 0`, reduced by GCD after each operation. `makeRat` handles sign normalisation and reduction. Powers use repeated squaring on numerator and denominator separately, which stays reduced because gcd(p, q) = 1 is preserved. Negative exponents swap numerator and denominator.

3. **Parser.** The line is tokenised first. Invalid characters are a syntax error. A recursive-descent parser then builds an AST, so the whole line is validated before any evaluation or variable change. The grammar gives `^` right-associativity and lets the exponent start with unary minus, as specified.

4. **Evaluation and output.** The AST is evaluated left to right, and the first error stops the line. `: K` rounds with exact halves away from zero using `floor((2N+M)/(2M))` on integers, then inserts the decimal point. The sign is dropped when the rounded value is zero.

I did not compile or run this. I checked the division routine by hand on a two-limb example (10^18 / (10^9+1) gives quotient 999999999 and remainder 1) and traced the sample cases.

```cpp
#include <bits/stdc++.h>
using namespace std;

typedef unsigned long long u64;
typedef long long i64;
typedef vector<u64> Mag;
static const u64 BASE = 1000000000ULL;

// ---------- magnitude arithmetic (base 1e9, little endian, trimmed) ----------

static void trim(Mag& a) {
    while (!a.empty() && a.back() == 0) a.pop_back();
}

static int cmpMag(const Mag& a, const Mag& b) {
    if (a.size() != b.size()) return a.size() < b.size() ? -1 : 1;
    for (size_t i = a.size(); i-- > 0;) {
        if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    }
    return 0;
}

static Mag addMag(const Mag& a, const Mag& b) {
    size_t n = max(a.size(), b.size());
    Mag r(n);
    u64 c = 0;
    for (size_t i = 0; i < n; i++) {
        u64 s = c;
        if (i < a.size()) s += a[i];
        if (i < b.size()) s += b[i];
        if (s >= BASE) { r[i] = s - BASE; c = 1; }
        else { r[i] = s; c = 0; }
    }
    if (c) r.push_back(c);
    trim(r);
    return r;
}

// requires a >= b
static Mag subMag(const Mag& a, const Mag& b) {
    Mag r(a.size());
    i64 borrow = 0;
    for (size_t i = 0; i < a.size(); i++) {
        i64 t = (i64)a[i] - borrow - (i < b.size() ? (i64)b[i] : 0);
        if (t < 0) { t += (i64)BASE; borrow = 1; }
        else borrow = 0;
        r[i] = (u64)t;
    }
    trim(r);
    return r;
}

static Mag mulMag(const Mag& a, const Mag& b) {
    if (a.empty() || b.empty()) return Mag();
    Mag r(a.size() + b.size(), 0);
    for (size_t i = 0; i < a.size(); i++) {
        u64 c = 0;
        for (size_t j = 0; j < b.size(); j++) {
            u64 cur = r[i + j] + a[i] * b[j] + c;
            r[i + j] = cur % BASE;
            c = cur / BASE;
        }
        size_t k = i + b.size();
        while (c) {
            u64 cur = r[k] + c;
            r[k] = cur % BASE;
            c = cur / BASE;
            k++;
        }
    }
    trim(r);
    return r;
}

// result has a.size()+1 limbs (not trimmed)
static Mag mulSmall(const Mag& a, u64 m) {
    Mag r(a.size() + 1, 0);
    u64 c = 0;
    for (size_t i = 0; i < a.size(); i++) {
        u64 cur = a[i] * m + c;
        r[i] = cur % BASE;
        c = cur / BASE;
    }
    r[a.size()] = c;
    return r;
}

static void divSmall(const Mag& a, u64 m, Mag& q, u64& rem) {
    q.assign(a.size(), 0);
    u64 r = 0;
    for (size_t i = a.size(); i-- > 0;) {
        u64 cur = r * BASE + a[i];
        q[i] = cur / m;
        r = cur % m;
    }
    trim(q);
    rem = r;
}

// b nonzero, a and b trimmed
static void divmodMag(const Mag& a, const Mag& b, Mag& q, Mag& r) {
    if (cmpMag(a, b) < 0) {
        q.clear();
        r = a;
        return;
    }
    if (b.size() == 1) {
        u64 rem = 0;
        divSmall(a, b[0], q, rem);
        r.clear();
        if (rem) r.push_back(rem);
        return;
    }
    u64 f = BASE / (b.back() + 1);
    Mag u = mulSmall(a, f);      // size a.size()+1
    Mag v = mulSmall(b, f);
    trim(v);
    size_t n = v.size();
    size_t m = a.size() - n;
    q.assign(m + 1, 0);
    for (size_t jj = m + 1; jj-- > 0;) {
        size_t j = jj;
        u64 num = u[j + n] * BASE + u[j + n - 1];
        u64 qhat = num / v[n - 1];
        u64 rhat = num % v[n - 1];
        while (qhat >= BASE || qhat * v[n - 2] > BASE * rhat + u[j + n - 2]) {
            qhat--;
            rhat += v[n - 1];
            if (rhat >= BASE) break;
        }
        // multiply and subtract
        u64 carry = 0;
        i64 borrow = 0;
        for (size_t i = 0; i < n; i++) {
            u64 p = qhat * v[i] + carry;
            carry = p / BASE;
            i64 t = (i64)u[i + j] - (i64)(p % BASE) - borrow;
            if (t < 0) { t += (i64)BASE; borrow = 1; }
            else borrow = 0;
            u[i + j] = (u64)t;
        }
        i64 t = (i64)u[j + n] - (i64)carry - borrow;
        if (t < 0) {
            // add back
            qhat--;
            u64 c = 0;
            for (size_t i = 0; i < n; i++) {
                u64 s = u[i + j] + v[i] + c;
                if (s >= BASE) { u[i + j] = s - BASE; c = 1; }
                else { u[i + j] = s; c = 0; }
            }
            u[j + n] = 0;
        } else {
            u[j + n] = (u64)t;
        }
        q[j] = qhat;
    }
    Mag rr(u.begin(), u.begin() + n);
    trim(rr);
    u64 rem = 0;
    Mag rq;
    divSmall(rr, f, rq, rem);
    r = rq;
    trim(q);
}

static Mag gcdMag(Mag a, Mag b) {
    while (!b.empty()) {
        Mag q, r;
        divmodMag(a, b, q, r);
        a = std::move(b);
        b = std::move(r);
    }
    return a;
}

static Mag strToMag(const string& s) {
    Mag r;
    for (int end = (int)s.size(); end > 0; end -= 9) {
        int st = max(0, end - 9);
        u64 v = 0;
        for (int i = st; i < end; i++) v = v * 10 + (u64)(s[i] - '0');
        r.push_back(v);
    }
    trim(r);
    return r;
}

static string magToString(const Mag& m) {
    if (m.empty()) return "0";
    string s = to_string(m.back());
    char buf[16];
    for (size_t i = m.size() - 1; i-- > 0;) {
        snprintf(buf, sizeof buf, "%09llu", m[i]);
        s += buf;
    }
    return s;
}

static Mag powMag(Mag base, u64 e) {
    Mag r{1};
    while (e) {
        if (e & 1) r = mulMag(r, base);
        e >>= 1;
        if (e) base = mulMag(base, base);
    }
    return r;
}

// ---------- signed big integers and rationals ----------

struct Big {
    bool neg = false;
    Mag m;
};

static Big mkBig(bool neg, Mag m) {
    trim(m);
    Big b;
    b.neg = neg && !m.empty();
    b.m = std::move(m);
    return b;
}

static Big bigAdd(const Big& a, const Big& b) {
    if (a.neg == b.neg) return mkBig(a.neg, addMag(a.m, b.m));
    int c = cmpMag(a.m, b.m);
    if (c == 0) return Big();
    if (c > 0) return mkBig(a.neg, subMag(a.m, b.m));
    return mkBig(b.neg, subMag(b.m, a.m));
}

static Big bigNeg(const Big& a) { return mkBig(!a.neg, a.m); }

static Big bigMul(const Big& a, const Big& b) {
    return mkBig(a.neg != b.neg, mulMag(a.m, b.m));
}

struct Rat {
    Big p;
    Big q;  // always positive
    Rat() { q.m = Mag{1}; }
};

static Rat makeRat(Big p, Big q) {
    if (q.neg) {
        q.neg = false;
        p.neg = !p.neg;
    }
    if (p.m.empty()) {
        p.neg = false;
        q.m = Mag{1};
    } else {
        p.neg = p.neg && !p.m.empty();
        bool isOne = (q.m.size() == 1 && q.m[0] == 1);
        if (!isOne) {
            Mag g = gcdMag(p.m, q.m);
            if (!(g.size() == 1 && g[0] == 1)) {
                Mag t, rr;
                divmodMag(p.m, g, t, rr);
                p.m = t;
                divmodMag(q.m, g, t, rr);
                q.m = t;
            }
        }
    }
    Rat r;
    r.p = p;
    r.q = q;
    return r;
}

static Rat ratAdd(const Rat& a, const Rat& b) {
    Big p = bigAdd(bigMul(a.p, b.q), bigMul(b.p, a.q));
    Big q = bigMul(a.q, b.q);
    return makeRat(p, q);
}

static Rat ratSub(const Rat& a, const Rat& b) {
    Big p = bigAdd(bigMul(a.p, b.q), bigNeg(bigMul(b.p, a.q)));
    Big q = bigMul(a.q, b.q);
    return makeRat(p, q);
}

static Rat ratMul(const Rat& a, const Rat& b) {
    return makeRat(bigMul(a.p, b.p), bigMul(a.q, b.q));
}

static Rat ratDiv(const Rat& a, const Rat& b) {
    return makeRat(bigMul(a.p, b.q), bigMul(a.q, b.p));
}

static Rat ratNeg(const Rat& a) {
    Rat r;
    r.p = bigNeg(a.p);
    r.q = a.q;
    return r;
}

struct EvalErr {
    string msg;
};

static Rat ratPow(const Rat& a, const Rat& b) {
    bool isInt = (b.q.m.size() == 1 && b.q.m[0] == 1);
    if (!isInt) throw EvalErr{"non-integer exponent"};
    if (b.p.m.size() > 1) throw EvalErr{"exponent too large"};
    u64 e = b.p.m.empty() ? 0 : b.p.m[0];
    if (e > 1000) throw EvalErr{"exponent too large"};
    bool negExp = b.p.neg && e != 0;
    if (negExp && a.p.m.empty()) throw EvalErr{"division by zero"};
    Mag P = powMag(a.p.m, e);
    Mag Q = powMag(a.q.m, e);
    bool sign = a.p.neg && (e & 1);
    Rat r;
    if (negExp) {
        // 1/(sign*P/Q) = sign*Q/P, already coprime
        r.p = mkBig(sign, Q);
        r.q = mkBig(false, P);
    } else {
        r.p = mkBig(sign, P);
        r.q = mkBig(false, Q);
    }
    return r;
}

static Rat ratFunc(int f, const Rat& a) {
    Rat r;
    if (f == 4) { r.p = a.p; return r; }        // num
    if (f == 5) { r.p = a.q; return r; }        // den
    if (f == 3) { r.p = a.p; r.p.neg = false; return r; }  // abs
    Mag Q, R;
    divmodMag(a.p.m, a.q.m, Q, R);
    bool rem = !R.empty();
    if (f == 0) {  // floor
        if (!a.p.neg) r.p = mkBig(false, Q);
        else r.p = mkBig(true, rem ? addMag(Q, Mag{1}) : Q);
    } else if (f == 1) {  // ceil
        if (!a.p.neg) r.p = mkBig(false, rem ? addMag(Q, Mag{1}) : Q);
        else r.p = mkBig(true, Q);
    } else {  // round half away from zero
        Mag N = addMag(addMag(a.p.m, a.p.m), a.q.m);
        Mag M = addMag(a.q.m, a.q.m);
        Mag t, rr;
        divmodMag(N, M, t, rr);
        r.p = mkBig(a.p.neg, t);
    }
    return r;
}

static string ratToString(const Rat& a) {
    string s = (a.p.neg ? "-" : "") + magToString(a.p.m);
    bool isOne = (a.q.m.size() == 1 && a.q.m[0] == 1);
    if (!isOne) s += "/" + magToString(a.q.m);
    return s;
}

static string roundPlaces(const Rat& a, int K) {
    Mag pw = strToMag("1" + string(K, '0'));
    Mag N = mulMag(a.p.m, pw);
    Mag numr = addMag(addMag(N, N), a.q.m);
    Mag den = addMag(a.q.m, a.q.m);
    Mag t, rr;
    divmodMag(numr, den, t, rr);
    bool neg = a.p.neg && !t.empty();
    string s = magToString(t);
    string res;
    if (K == 0) {
        res = s;
    } else {
        if ((int)s.size() < K + 1) s = string((size_t)(K + 1) - s.size(), '0') + s;
        res = s.substr(0, s.size() - K) + "." + s.substr(s.size() - K);
    }
    return neg ? "-" + res : res;
}

static Rat parseNumber(const string& s) {
    size_t dot = s.find('.');
    string digits;
    size_t frac = 0;
    if (dot == string::npos) {
        digits = s;
    } else {
        digits = s.substr(0, dot) + s.substr(dot + 1);
        frac = s.size() - dot - 1;
    }
    Big num = mkBig(false, strToMag(digits));
    Big den = mkBig(false, strToMag("1" + string(frac, '0')));
    return makeRat(num, den);
}

// ---------- tokenizer ----------

enum { T_NUM = 0, T_NAME = 1, T_OP = 2, T_END = 3 };

struct Tok {
    int t;
    string s;
};

static bool isDig(char c) { return c >= '0' && c <= '9'; }
static bool isAlpha(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static bool tokenize(const string& s, vector<Tok>& out) {
    size_t i = 0, n = s.size();
    while (i < n) {
        char c = s[i];
        if (c == ' ' || c == '\t') { i++; continue; }
        if (isDig(c)) {
            size_t st = i;
            while (i < n && isDig(s[i])) i++;
            if (i + 1 < n && s[i] == '.' && isDig(s[i + 1])) {
                i++;
                while (i < n && isDig(s[i])) i++;
            }
            out.push_back({T_NUM, s.substr(st, i - st)});
            continue;
        }
        if (isAlpha(c)) {
            size_t st = i;
            while (i < n && (isAlpha(s[i]) || isDig(s[i]))) i++;
            out.push_back({T_NAME, s.substr(st, i - st)});
            continue;
        }
        if (c != '\0' && strchr("+-*/^()=:", c)) {
            out.push_back({T_OP, string(1, c)});
            i++;
            continue;
        }
        return false;
    }
    out.push_back({T_END, ""});
    return true;
}

static int funcId(const string& s) {
    if (s == "floor") return 0;
    if (s == "ceil") return 1;
    if (s == "round") return 2;
    if (s == "abs") return 3;
    if (s == "num") return 4;
    if (s == "den") return 5;
    return -1;
}

// ---------- AST and parser ----------

struct SyntaxErr {};

struct Node {
    int kind = 0;  // 0 const, 1 var, 2 func, 3 neg, 4 binop
    Rat val;
    string name;
    int fn = -1;
    char op = 0;
    unique_ptr<Node> a, b;
};

static unique_ptr<Node> mkNode(int kind) {
    auto n = make_unique<Node>();
    n->kind = kind;
    return n;
}

struct Parser {
    const vector<Tok>& toks;
    size_t pos = 0;
    explicit Parser(const vector<Tok>& t) : toks(t) {}

    bool isOp(char c) const { return toks[pos].t == T_OP && toks[pos].s[0] == c; }
    void expectOp(char c) {
        if (!isOp(c)) throw SyntaxErr{};
        pos++;
    }

    unique_ptr<Node> expr() {
        auto l = term();
        while (toks[pos].t == T_OP && (toks[pos].s[0] == '+' || toks[pos].s[0] == '-')) {
            char op = toks[pos].s[0];
            pos++;
            auto r = term();
            auto n = mkNode(4);
            n->op = op;
            n->a = std::move(l);
            n->b = std::move(r);
            l = std::move(n);
        }
        return l;
    }

    unique_ptr<Node> term() {
        auto l = factor();
        while (toks[pos].t == T_OP && (toks[pos].s[0] == '*' || toks[pos].s[0] == '/')) {
            char op = toks[pos].s[0];
            pos++;
            auto r = factor();
            auto n = mkNode(4);
            n->op = op;
            n->a = std::move(l);
            n->b = std::move(r);
            l = std::move(n);
        }
        return l;
    }

    unique_ptr<Node> factor() {
        if (isOp('-')) {
            pos++;
            auto n = mkNode(3);
            n->a = factor();
            return n;
        }
        return power();
    }

    unique_ptr<Node> power() {
        auto a = atom();
        if (isOp('^')) {
            pos++;
            auto b = factor();
            auto n = mkNode(4);
            n->op = '^';
            n->a = std::move(a);
            n->b = std::move(b);
            return n;
        }
        return a;
    }

    unique_ptr<Node> atom() {
        const Tok& t = toks[pos];
        if (t.t == T_NUM) {
            pos++;
            auto n = mkNode(0);
            n->val = parseNumber(t.s);
            return n;
        }
        if (t.t == T_NAME) {
            int f = funcId(t.s);
            if (f >= 0) {
                pos++;
                expectOp('(');
                auto n = mkNode(2);
                n->fn = f;
                n->a = expr();
                expectOp(')');
                return n;
            }
            pos++;
            auto n = mkNode(1);
            n->name = t.s;
            return n;
        }
        if (isOp('(')) {
            pos++;
            auto e = expr();
            expectOp(')');
            return e;
        }
        throw SyntaxErr{};
    }
};

// ---------- evaluation ----------

static Rat evalNode(const Node* n, map<string, Rat>& vars) {
    switch (n->kind) {
        case 0:
            return n->val;
        case 1: {
            auto it = vars.find(n->name);
            if (it == vars.end()) throw EvalErr{"undefined variable " + n->name};
            return it->second;
        }
        case 2: {
            Rat a = evalNode(n->a.get(), vars);
            return ratFunc(n->fn, a);
        }
        case 3: {
            Rat a = evalNode(n->a.get(), vars);
            return ratNeg(a);
        }
        case 4: {
            Rat l = evalNode(n->a.get(), vars);
            Rat r = evalNode(n->b.get(), vars);
            switch (n->op) {
                case '+': return ratAdd(l, r);
                case '-': return ratSub(l, r);
                case '*': return ratMul(l, r);
                case '/':
                    if (r.p.m.empty()) throw EvalErr{"division by zero"};
                    return ratDiv(l, r);
                case '^': return ratPow(l, r);
            }
            break;
        }
    }
    return Rat();
}

// ---------- main ----------

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    map<string, Rat> vars;
    string out;
    string line;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        vector<Tok> toks;
        if (!tokenize(line, toks)) {
            out += "ERROR syntax\n";
            continue;
        }
        if (toks.size() == 1) continue;  // blank line

        bool assign = false;
        string name;
        unique_ptr<Node> e;
        int places = -1;
        try {
            Parser P(toks);
            if (toks[0].t == T_NAME && funcId(toks[0].s) < 0 &&
                toks[1].t == T_OP && toks[1].s[0] == '=') {
                assign = true;
                name = toks[0].s;
                P.pos = 2;
            }
            e = P.expr();
            if (!assign && P.isOp(':')) {
                P.pos++;
                const Tok& t = toks[P.pos];
                if (t.t != T_NUM || t.s.find('.') != string::npos) throw SyntaxErr{};
                int v = 0;
                for (char c : t.s) {
                    v = v * 10 + (c - '0');
                    if (v > 1000) v = 1000;
                }
                if (v > 100) throw SyntaxErr{};
                places = v;
                P.pos++;
            }
            if (toks[P.pos].t != T_END) throw SyntaxErr{};
        } catch (SyntaxErr&) {
            out += "ERROR syntax\n";
            continue;
        }

        try {
            Rat v = evalNode(e.get(), vars);
            if (assign) {
                out += ratToString(v) + "\n";
                vars[name] = v;
            } else if (places >= 0) {
                out += roundPlaces(v, places) + "\n";
            } else {
                out += ratToString(v) + "\n";
            }
        } catch (EvalErr& er) {
            out += "ERROR " + er.msg + "\n";
        }
    }
    cout << out;
    return 0;
}
```