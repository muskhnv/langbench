```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

// ---------------- Lexer ----------------
enum TK { T_INT, T_ID, T_KW, T_OP, T_INVALID, T_EOF };

struct Tok {
    TK k = T_INVALID;
    string s;
    ll val = 0;
    int id = -1;
    int line = 1;
};

static unordered_map<string, int> idMap;

static int internId(const string& s) {
    auto it = idMap.find(s);
    if (it != idMap.end()) return it->second;
    int id = (int)idMap.size();
    idMap.emplace(s, id);
    return id;
}

static bool isKeyword(const string& s) {
    static const set<string> kw = {"fn", "let", "if", "else", "while", "break",
                                   "continue", "return", "print", "array", "len"};
    return kw.count(s) > 0;
}

static bool isLetter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
static bool isDigit(char c) { return c >= '0' && c <= '9'; }

static vector<Tok> lex(const string& src) {
    vector<Tok> toks;
    size_t n = src.size(), i = 0;
    int line = 1;
    while (i < n) {
        char c = src[i];
        if (c == '\n') { line++; i++; continue; }
        if (c == ' ' || c == '\t' || c == '\r' || c == '\f' || c == '\v') { i++; continue; }
        if (c == '#') { while (i < n && src[i] != '\n') i++; continue; }
        Tok t;
        t.line = line;
        if (isDigit(c)) {
            size_t j = i;
            while (j < n && isDigit(src[j])) j++;
            ll v = 0;
            bool ok = true;
            for (size_t k = i; k < j; k++) {
                ll dg = src[k] - '0';
                if (v > (LLONG_MAX - dg) / 10) { ok = false; break; }
                v = v * 10 + dg;
            }
            t.k = ok ? T_INT : T_INVALID;
            t.val = v;
            i = j;
        } else if (isLetter(c)) {
            size_t j = i;
            while (j < n && (isLetter(src[j]) || isDigit(src[j]))) j++;
            string w = src.substr(i, j - i);
            if (isKeyword(w)) { t.k = T_KW; t.s = w; }
            else { t.k = T_ID; t.id = internId(w); t.s = w; }
            i = j;
        } else {
            static const char* twos[] = {"==", "!=", "<=", ">=", "&&", "||"};
            bool found = false;
            if (i + 1 < n) {
                for (const char* op : twos) {
                    if (src[i] == op[0] && src[i + 1] == op[1]) {
                        t.k = T_OP; t.s = op; found = true; break;
                    }
                }
            }
            if (found) {
                i += 2;
            } else {
                if (c != '\0' && strchr("+-*/%<>!=()[]{},;", c)) { t.k = T_OP; t.s = string(1, c); }
                else t.k = T_INVALID;
                i++;
            }
        }
        toks.push_back(t);
    }
    return toks;
}

// ---------------- AST ----------------
enum EK { E_INT, E_VAR, E_INDEX, E_ARRLIT, E_NEWARR, E_LEN, E_CALL, E_NEG, E_NOT,
          E_ADD, E_SUB, E_MUL, E_DIV, E_MOD, E_LT, E_LE, E_GT, E_GE, E_EQ, E_NE, E_AND, E_OR };

struct Expr {
    EK k = E_INT;
    int line = 0;
    ll val = 0;
    int id = -1;
    bool paren = false;
    vector<Expr*> kids;
};

enum SK { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONT, S_RET, S_BLOCK };

struct Stmt {
    SK k = S_EXPR;
    int line = 0;
    int id = -1;
    int varLine = 0;
    Expr* e = nullptr;
    vector<Expr*> idx;
    vector<int> idxLines;
    vector<Stmt*> body, elseBody;
    bool hasElse = false;
};

struct FuncDef {
    int id = -1;
    int line = 0;
    vector<int> params;
    vector<Stmt*> body;
};

static map<int, FuncDef*> gFuncs;

static Expr* mkE(EK k, int line) { Expr* e = new Expr(); e->k = k; e->line = line; return e; }
static Stmt* mkS(SK k, int line) { Stmt* s = new Stmt(); s->k = k; s->line = line; return s; }
static Expr* mkBin(EK k, int line, Expr* a, Expr* b) { Expr* e = mkE(k, line); e->kids = {a, b}; return e; }

// ---------------- Parser ----------------
struct SyntaxErr { int line; };

struct Parser {
    const vector<Tok>& toks;
    size_t pos = 0;
    Tok eofTok;
    vector<set<int>> blocks;
    int loopDepth = 0;
    bool inFunc = false;
    set<int> funcNames;
    vector<Stmt*> top;

    explicit Parser(const vector<Tok>& t) : toks(t) {}

    const Tok& cur() {
        if (pos < toks.size()) return toks[pos];
        eofTok.k = T_EOF;
        eofTok.line = toks.empty() ? 1 : toks.back().line;
        return eofTok;
    }
    void adv() { if (pos < toks.size()) pos++; }
    bool isOp(const char* s) { const Tok& t = cur(); return t.k == T_OP && t.s == s; }
    bool isKw(const char* s) { const Tok& t = cur(); return t.k == T_KW && t.s == s; }
    [[noreturn]] void fail() { throw SyntaxErr{cur().line}; }
    void expectOp(const char* s) { if (!isOp(s)) fail(); adv(); }

    Expr* parseExpr() {
        Expr* l = parseAnd();
        while (isOp("||")) {
            int ln = cur().line; adv();
            Expr* r = parseAnd();
            l = mkBin(E_OR, ln, l, r);
        }
        return l;
    }
    Expr* parseAnd() {
        Expr* l = parseEq();
        while (isOp("&&")) {
            int ln = cur().line; adv();
            Expr* r = parseEq();
            l = mkBin(E_AND, ln, l, r);
        }
        return l;
    }
    Expr* parseEq() {
        Expr* l = parseRel();
        if (isOp("==") || isOp("!=")) {
            EK k = isOp("==") ? E_EQ : E_NE;
            int ln = cur().line; adv();
            Expr* r = parseRel();
            l = mkBin(k, ln, l, r);
        }
        return l;
    }
    Expr* parseRel() {
        Expr* l = parseSum();
        if (isOp("<") || isOp("<=") || isOp(">") || isOp(">=")) {
            EK k = isOp("<") ? E_LT : isOp("<=") ? E_LE : isOp(">") ? E_GT : E_GE;
            int ln = cur().line; adv();
            Expr* r = parseSum();
            l = mkBin(k, ln, l, r);
        }
        return l;
    }
    Expr* parseSum() {
        Expr* l = parseProd();
        while (isOp("+") || isOp("-")) {
            EK k = isOp("+") ? E_ADD : E_SUB;
            int ln = cur().line; adv();
            Expr* r = parseProd();
            l = mkBin(k, ln, l, r);
        }
        return l;
    }
    Expr* parseProd() {
        Expr* l = parseUnary();
        while (isOp("*") || isOp("/") || isOp("%")) {
            EK k = isOp("*") ? E_MUL : isOp("/") ? E_DIV : E_MOD;
            int ln = cur().line; adv();
            Expr* r = parseUnary();
            l = mkBin(k, ln, l, r);
        }
        return l;
    }
    Expr* parseUnary() {
        if (isOp("-") || isOp("!")) {
            EK k = isOp("-") ? E_NEG : E_NOT;
            int ln = cur().line; adv();
            Expr* o = parseUnary();
            Expr* e = mkE(k, ln);
            e->kids = {o};
            return e;
        }
        return parsePostfix();
    }
    Expr* parsePostfix() {
        Expr* e = parsePrimary();
        while (isOp("[")) {
            int ln = cur().line; adv();
            Expr* i = parseExpr();
            expectOp("]");
            Expr* x = mkE(E_INDEX, ln);
            x->kids = {e, i};
            e = x;
        }
        return e;
    }
    void parseArgs(vector<Expr*>& out, const char* close) {
        if (isOp(close)) return;
        out.push_back(parseExpr());
        while (isOp(",")) { adv(); out.push_back(parseExpr()); }
    }
    Expr* parsePrimary() {
        const Tok& t = cur();
        if (t.k == T_INT) {
            Expr* e = mkE(E_INT, t.line);
            e->val = t.val;
            adv();
            return e;
        }
        if (t.k == T_ID) {
            int id = t.id; int ln = t.line;
            adv();
            if (isOp("(")) {
                adv();
                Expr* e = mkE(E_CALL, ln);
                e->id = id;
                parseArgs(e->kids, ")");
                expectOp(")");
                return e;
            }
            Expr* e = mkE(E_VAR, ln);
            e->id = id;
            return e;
        }
        if (isKw("array") || isKw("len")) {
            EK k = isKw("array") ? E_NEWARR : E_LEN;
            int ln = cur().line; adv();
            expectOp("(");
            Expr* a = parseExpr();
            expectOp(")");
            Expr* e = mkE(k, ln);
            e->kids = {a};
            return e;
        }
        if (isOp("(")) {
            adv();
            Expr* e = parseExpr();
            expectOp(")");
            e->paren = true;
            return e;
        }
        if (isOp("[")) {
            int ln = cur().line; adv();
            Expr* e = mkE(E_ARRLIT, ln);
            parseArgs(e->kids, "]");
            expectOp("]");
            return e;
        }
        fail();
    }

    vector<Stmt*> parseBlock() {
        expectOp("{");
        blocks.emplace_back();
        vector<Stmt*> v;
        while (!isOp("}")) v.push_back(parseStmt());
        blocks.pop_back();
        adv();
        return v;
    }

    Stmt* parseIf() {
        int ln = cur().line;
        adv();
        expectOp("(");
        Expr* c = parseExpr();
        expectOp(")");
        Stmt* s = mkS(S_IF, ln);
        s->e = c;
        s->body = parseBlock();
        if (isKw("else")) {
            adv();
            s->hasElse = true;
            if (isKw("if")) s->elseBody.push_back(parseIf());
            else s->elseBody = parseBlock();
        }
        return s;
    }

    Stmt* parseStmt() {
        int ln = cur().line;
        if (isKw("let")) {
            adv();
            const Tok& nt = cur();
            if (nt.k != T_ID) fail();
            int id = nt.id;
            int nl = nt.line;
            if (blocks.back().count(id)) throw SyntaxErr{nl};
            blocks.back().insert(id);
            adv();
            expectOp("=");
            Stmt* s = mkS(S_LET, ln);
            s->id = id;
            s->e = parseExpr();
            expectOp(";");
            return s;
        }
        if (isKw("print")) {
            adv();
            Stmt* s = mkS(S_PRINT, ln);
            s->e = parseExpr();
            expectOp(";");
            return s;
        }
        if (isKw("if")) return parseIf();
        if (isKw("while")) {
            adv();
            expectOp("(");
            Expr* c = parseExpr();
            expectOp(")");
            loopDepth++;
            vector<Stmt*> b = parseBlock();
            loopDepth--;
            Stmt* s = mkS(S_WHILE, ln);
            s->e = c;
            s->body = b;
            return s;
        }
        if (isKw("break")) {
            if (loopDepth == 0) throw SyntaxErr{ln};
            adv();
            expectOp(";");
            return mkS(S_BREAK, ln);
        }
        if (isKw("continue")) {
            if (loopDepth == 0) throw SyntaxErr{ln};
            adv();
            expectOp(";");
            return mkS(S_CONT, ln);
        }
        if (isKw("return")) {
            if (!inFunc) throw SyntaxErr{ln};
            adv();
            Stmt* s = mkS(S_RET, ln);
            if (!isOp(";")) s->e = parseExpr();
            expectOp(";");
            return s;
        }
        if (isOp("{")) {
            Stmt* s = mkS(S_BLOCK, ln);
            s->body = parseBlock();
            return s;
        }
        Expr* e = parseExpr();
        if (isOp("=")) {
            Expr* base = nullptr;
            vector<Expr*> chain;
            bool ok = false;
            if (!e->paren) {
                if (e->k == E_VAR) { ok = true; base = e; }
                else if (e->k == E_INDEX) {
                    Expr* c = e;
                    bool good = true;
                    while (c->k == E_INDEX) {
                        chain.push_back(c);
                        c = c->kids[0];
                        if (c->paren) { good = false; break; }
                    }
                    if (good && c->k == E_VAR) { ok = true; base = c; }
                }
            }
            if (!ok) throw SyntaxErr{cur().line};
            adv();
            Stmt* s = mkS(S_ASSIGN, ln);
            s->id = base->id;
            s->varLine = base->line;
            for (int j = (int)chain.size() - 1; j >= 0; j--) {
                s->idx.push_back(chain[j]->kids[1]);
                s->idxLines.push_back(chain[j]->line);
            }
            s->e = parseExpr();
            expectOp(";");
            return s;
        }
        expectOp(";");
        Stmt* s = mkS(S_EXPR, ln);
        s->e = e;
        return s;
    }

    void parseParam(FuncDef* f) {
        const Tok& t = cur();
        if (t.k != T_ID) fail();
        if (blocks.back().count(t.id)) throw SyntaxErr{t.line};
        blocks.back().insert(t.id);
        f->params.push_back(t.id);
        adv();
    }

    void parseFunc() {
        adv();  // fn
        const Tok& nt = cur();
        if (nt.k != T_ID) fail();
        int id = nt.id;
        int nl = nt.line;
        if (funcNames.count(id)) throw SyntaxErr{nl};
        funcNames.insert(id);
        adv();
        expectOp("(");
        FuncDef* f = new FuncDef();
        f->id = id;
        f->line = nl;
        blocks.emplace_back();
        if (!isOp(")")) {
            parseParam(f);
            while (isOp(",")) { adv(); parseParam(f); }
        }
        expectOp(")");
        bool savedIn = inFunc;
        int savedLoop = loopDepth;
        inFunc = true;
        loopDepth = 0;
        expectOp("{");
        while (!isOp("}")) f->body.push_back(parseStmt());
        adv();
        inFunc = savedIn;
        loopDepth = savedLoop;
        blocks.pop_back();
        gFuncs[id] = f;
    }

    void parseProgram() {
        blocks.emplace_back();
        while (pos < toks.size()) {
            if (isKw("fn")) parseFunc();
            else top.push_back(parseStmt());
        }
    }
};

// ---------------- Interpreter ----------------
struct Arr;
struct Val {
    bool isArr;
    ll i;
    Arr* a;
};
struct Arr { vector<Val> v; };

static Val mkInt(ll x) { return Val{false, x, nullptr}; }
static Val mkArrV(Arr* a) { return Val{true, 0, a}; }

struct RtErr { int line; const char* kind; };

typedef vector<pair<int, Val>> Scope;
struct Frame { vector<Scope> scopes; };

enum St { NORM, BRK, CONT, RET };

static Frame* cur = nullptr;
static int activeCalls = 0;
static Val retVal{false, 0, nullptr};
static string outBuf;

static Val* findVar(int id) {
    auto& sc = cur->scopes;
    for (int s = (int)sc.size() - 1; s >= 0; --s) {
        auto& v = sc[s];
        for (int k = (int)v.size() - 1; k >= 0; --k)
            if (v[k].first == id) return &v[k].second;
    }
    return nullptr;
}

static Val indexGet(const Val& a, const Val& idx, int line) {
    if (!a.isArr || idx.isArr) throw RtErr{line, "type error"};
    if (idx.i < 0 || idx.i >= (ll)a.a->v.size()) throw RtErr{line, "index out of range"};
    return a.a->v[(size_t)idx.i];
}

static void printVal(const Val& v, string& o, vector<Arr*>& stk) {
    if (!v.isArr) { o += to_string(v.i); return; }
    o += '[';
    stk.push_back(v.a);
    const vector<Val>& elems = v.a->v;
    for (size_t k = 0; k < elems.size(); k++) {
        if (k) o += ", ";
        const Val& x = elems[k];
        if (x.isArr && find(stk.begin(), stk.end(), x.a) != stk.end()) o += "[...]";
        else printVal(x, o, stk);
    }
    stk.pop_back();
    o += ']';
}

static Val callFunc(Expr* e);
static St execBlock(const vector<Stmt*>& b);
static St exec(Stmt* s);

static Val eval(Expr* e) {
    switch (e->k) {
    case E_INT: return mkInt(e->val);
    case E_VAR: {
        Val* p = findVar(e->id);
        if (!p) throw RtErr{e->line, "undefined variable"};
        return *p;
    }
    case E_INDEX: {
        Val a = eval(e->kids[0]);
        Val i = eval(e->kids[1]);
        return indexGet(a, i, e->line);
    }
    case E_ARRLIT: {
        Arr* A = new Arr();
        for (Expr* k : e->kids) {
            Val v = eval(k);
            A->v.push_back(v);
        }
        return mkArrV(A);
    }
    case E_NEWARR: {
        Val n = eval(e->kids[0]);
        if (n.isArr) throw RtErr{e->line, "type error"};
        if (n.i < 0) throw RtErr{e->line, "negative size"};
        Arr* A = new Arr();
        A->v.assign((size_t)n.i, mkInt(0));
        return mkArrV(A);
    }
    case E_LEN: {
        Val a = eval(e->kids[0]);
        if (!a.isArr) throw RtErr{e->line, "type error"};
        return mkInt((ll)a.a->v.size());
    }
    case E_CALL: return callFunc(e);
    case E_NEG: {
        Val a = eval(e->kids[0]);
        if (a.isArr) throw RtErr{e->line, "type error"};
        if (a.i == LLONG_MIN) throw RtErr{e->line, "overflow"};
        return mkInt(-a.i);
    }
    case E_NOT: {
        Val a = eval(e->kids[0]);
        if (a.isArr) throw RtErr{e->line, "type error"};
        return mkInt(a.i == 0);
    }
    case E_AND: {
        Val a = eval(e->kids[0]);
        if (a.isArr) throw RtErr{e->line, "type error"};
        if (a.i == 0) return mkInt(0);
        Val b = eval(e->kids[1]);
        if (b.isArr) throw RtErr{e->line, "type error"};
        return mkInt(b.i != 0);
    }
    case E_OR: {
        Val a = eval(e->kids[0]);
        if (a.isArr) throw RtErr{e->line, "type error"};
        if (a.i != 0) return mkInt(1);
        Val b = eval(e->kids[1]);
        if (b.isArr) throw RtErr{e->line, "type error"};
        return mkInt(b.i != 0);
    }
    case E_EQ:
    case E_NE: {
        Val a = eval(e->kids[0]);
        Val b = eval(e->kids[1]);
        bool eq;
        if (!a.isArr && !b.isArr) eq = (a.i == b.i);
        else if (a.isArr && b.isArr) eq = (a.a == b.a);
        else throw RtErr{e->line, "type error"};
        return mkInt(e->k == E_EQ ? (ll)eq : (ll)!eq);
    }
    default: break;
    }
    Val a = eval(e->kids[0]);
    Val b = eval(e->kids[1]);
    if (a.isArr || b.isArr) throw RtErr{e->line, "type error"};
    ll r;
    switch (e->k) {
    case E_ADD:
        if (__builtin_add_overflow(a.i, b.i, &r)) throw RtErr{e->line, "overflow"};
        return mkInt(r);
    case E_SUB:
        if (__builtin_sub_overflow(a.i, b.i, &r)) throw RtErr{e->line, "overflow"};
        return mkInt(r);
    case E_MUL:
        if (__builtin_mul_overflow(a.i, b.i, &r)) throw RtErr{e->line, "overflow"};
        return mkInt(r);
    case E_DIV:
        if (b.i == 0) throw RtErr{e->line, "division by zero"};
        if (a.i == LLONG_MIN && b.i == -1) throw RtErr{e->line, "overflow"};
        return mkInt(a.i / b.i);
    case E_MOD:
        if (b.i == 0) throw RtErr{e->line, "division by zero"};
        if (b.i == -1) return mkInt(0);
        return mkInt(a.i % b.i);
    case E_LT: return mkInt(a.i < b.i ? 1 : 0);
    case E_LE: return mkInt(a.i <= b.i ? 1 : 0);
    case E_GT: return mkInt(a.i > b.i ? 1 : 0);
    case E_GE: return mkInt(a.i >= b.i ? 1 : 0);
    default: return mkInt(0);
    }
}

static Val callFunc(Expr* e) {
    auto it = gFuncs.find(e->id);
    if (it == gFuncs.end()) throw RtErr{e->line, "undefined function"};
    FuncDef* f = it->second;
    if (e->kids.size() != f->params.size()) throw RtErr{e->line, "wrong argument count"};
    vector<Val> args;
    args.reserve(e->kids.size());
    for (Expr* k : e->kids) args.push_back(eval(k));
    if (activeCalls >= 1000) throw RtErr{e->line, "stack overflow"};
    Frame nf;
    nf.scopes.emplace_back();
    for (size_t i = 0; i < args.size(); i++) nf.scopes[0].push_back({f->params[i], args[i]});
    Frame* saved = cur;
    cur = &nf;
    activeCalls++;
    St st = execBlock(f->body);
    activeCalls--;
    cur = saved;
    if (st == RET) return retVal;
    return mkInt(0);
}

static St execBlock(const vector<Stmt*>& b) {
    for (Stmt* s : b) {
        St st = exec(s);
        if (st != NORM) return st;
    }
    return NORM;
}

static St runScoped(const vector<Stmt*>& b) {
    cur->scopes.emplace_back();
    St st = execBlock(b);
    cur->scopes.pop_back();
    return st;
}

static St exec(Stmt* s) {
    switch (s->k) {
    case S_LET: {
        Val v = eval(s->e);
        cur->scopes.back().push_back({s->id, v});
        return NORM;
    }
    case S_ASSIGN: {
        if (s->idx.empty()) {
            if (!findVar(s->id)) throw RtErr{s->varLine, "undefined variable"};
            Val v = eval(s->e);
            Val* p = findVar(s->id);
            *p = v;
            return NORM;
        }
        Val* p = findVar(s->id);
        if (!p) throw RtErr{s->varLine, "undefined variable"};
        Val c = *p;
        size_t k = s->idx.size();
        for (size_t j = 0; j + 1 < k; j++) {
            Val i = eval(s->idx[j]);
            c = indexGet(c, i, s->idxLines[j]);
        }
        Val ik = eval(s->idx[k - 1]);
        Val v = eval(s->e);
        int ln = s->idxLines[k - 1];
        if (!c.isArr || ik.isArr) throw RtErr{ln, "type error"};
        if (ik.i < 0 || ik.i >= (ll)c.a->v.size()) throw RtErr{ln, "index out of range"};
        c.a->v[(size_t)ik.i] = v;
        return NORM;
    }
    case S_EXPR: {
        eval(s->e);
        return NORM;
    }
    case S_PRINT: {
        Val v = eval(s->e);
        vector<Arr*> stk;
        printVal(v, outBuf, stk);
        outBuf += '\n';
        return NORM;
    }
    case S_IF: {
        Val c = eval(s->e);
        if (c.isArr) throw RtErr{s->line, "type error"};
        if (c.i != 0) return runScoped(s->body);
        if (s->hasElse) return runScoped(s->elseBody);
        return NORM;
    }
    case S_WHILE: {
        for (;;) {
            Val c = eval(s->e);
            if (c.isArr) throw RtErr{s->line, "type error"};
            if (c.i == 0) break;
            cur->scopes.emplace_back();
            St st = execBlock(s->body);
            cur->scopes.pop_back();
            if (st == BRK) break;
            if (st == RET) return RET;
        }
        return NORM;
    }
    case S_BREAK: return BRK;
    case S_CONT: return CONT;
    case S_RET: {
        if (s->e) retVal = eval(s->e);
        else retVal = mkInt(0);
        return RET;
    }
    case S_BLOCK: return runScoped(s->body);
    }
    return NORM;
}

int main() {
    string src((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    vector<Tok> toks = lex(src);
    Parser P(toks);
    try {
        P.parseProgram();
    } catch (SyntaxErr& e) {
        printf("SYNTAX ERROR line %d\n", e.line);
        return 0;
    }
    Frame top;
    top.scopes.emplace_back();
    cur = &top;
    try {
        execBlock(P.top);
    } catch (RtErr& e) {
        fputs(outBuf.c_str(), stdout);
        printf("RUNTIME ERROR line %d: %s\n", e.line, e.kind);
        return 0;
    }
    fputs(outBuf.c_str(), stdout);
    return 0;
}
```