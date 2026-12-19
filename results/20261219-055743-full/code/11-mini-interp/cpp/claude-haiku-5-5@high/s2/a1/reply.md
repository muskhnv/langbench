```cpp
#include <cstdio>
#include <cstring>
#include <climits>
#include <string>
#include <vector>
#include <set>
#include <unordered_map>
#include <memory>
#include <utility>
#include <sys/resource.h>

using namespace std;

struct SyntaxErr { int line; };
struct RtErr { int line; const char* kind; };

enum TokType { T_INT, T_ID, T_KW, T_OP, T_INVALID, T_END };
struct Tok { TokType type; string text; long long val; int line; };
static vector<Tok> toks;

static bool isDigitC(char c) { return c >= '0' && c <= '9'; }
static bool isIdStartC(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static void lexAll(const string& src) {
    static const char* kws[] = {"fn","let","if","else","while","break","continue","return","print","array","len"};
    static const char* twoOps[] = {"==","!=","<=",">=","&&","||"};
    int line = 1;
    size_t i = 0, n = src.size();
    while (i < n) {
        char c = src[i];
        if (c == '\n') { line++; i++; continue; }
        if (c == ' ' || c == '\t' || c == '\r' || c == '\f' || c == '\v') { i++; continue; }
        if (c == '#') { while (i < n && src[i] != '\n') i++; continue; }
        if (isDigitC(c)) {
            size_t j = i; long long v = 0; bool bad = false;
            while (j < n && isDigitC(src[j])) {
                int d = src[j] - '0';
                if (!bad) {
                    if (v > (LLONG_MAX - d) / 10) bad = true;
                    else v = v * 10 + d;
                }
                j++;
            }
            toks.push_back({bad ? T_INVALID : T_INT, src.substr(i, j - i), bad ? 0LL : v, line});
            i = j; continue;
        }
        if (isIdStartC(c)) {
            size_t j = i;
            while (j < n && (isIdStartC(src[j]) || isDigitC(src[j]))) j++;
            string w = src.substr(i, j - i);
            bool kw = false;
            for (const char* k : kws) if (w == k) { kw = true; break; }
            toks.push_back({kw ? T_KW : T_ID, w, 0LL, line});
            i = j; continue;
        }
        if (i + 1 < n) {
            string two = src.substr(i, 2);
            bool m = false;
            for (const char* t : twoOps) if (two == t) { m = true; break; }
            if (m) { toks.push_back({T_OP, two, 0LL, line}); i += 2; continue; }
        }
        if (c != '\0' && strchr("+-*/%<>!=()[]{},;", c)) {
            toks.push_back({T_OP, string(1, c), 0LL, line}); i++; continue;
        }
        toks.push_back({T_INVALID, string(1, c), 0LL, line});
        i++;
    }
    int last = toks.empty() ? 1 : toks.back().line;
    toks.push_back({T_END, "", 0LL, last});
}

enum EK { E_INT, E_VAR, E_INDEX, E_ARRLIT, E_ARRNEW, E_LEN, E_CALL, E_UNARY, E_BIN };
enum OpC { O_OR, O_AND, O_EQ, O_NE, O_LT, O_LE, O_GT, O_GE, O_ADD, O_SUB, O_MUL, O_DIV, O_MOD, O_NEG, O_NOT };
struct Expr {
    EK kind; int line; long long val = 0; int name = -1; OpC op = O_OR; bool paren = false;
    vector<Expr*> kids;
};
enum SK { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };
struct Stmt {
    SK kind; int line = 0; int name = -1; int nameLine = 0;
    Expr* e = nullptr;
    vector<Expr*> idx; vector<int> idxLines;
    vector<Stmt*> body, elseBody;
    bool hasElse = false;
};
struct Func { int name = -1; vector<int> params; vector<Stmt*> body; };

static size_t P = 0;
static unordered_map<string, int> nameIds;
static unordered_map<int, Func*> funcs;
static vector<set<int>> decl;
static int loopDepth = 0;
static bool inFunc = false;

static int intern(const string& s) {
    auto it = nameIds.find(s);
    if (it != nameIds.end()) return it->second;
    int id = (int)nameIds.size();
    nameIds[s] = id;
    return id;
}
[[noreturn]] static void fail() { throw SyntaxErr{toks[P].line}; }
static bool isOp(const char* s) { return toks[P].type == T_OP && toks[P].text == s; }
static bool isKw(const char* s) { return toks[P].type == T_KW && toks[P].text == s; }
static void expectOp(const char* s) { if (!isOp(s)) fail(); P++; }

static Expr* mk(EK k, int line) { Expr* e = new Expr(); e->kind = k; e->line = line; return e; }
static Expr* mkBin(OpC op, int line, Expr* l, Expr* r) {
    Expr* e = mk(E_BIN, line); e->op = op; e->kids = {l, r}; return e;
}

static Expr* parseExpr();

static Expr* parsePrimary() {
    const Tok& t = toks[P];
    if (t.type == T_INT) {
        Expr* e = mk(E_INT, t.line); e->val = t.val; P++; return e;
    }
    if (t.type == T_ID) {
        int nm = intern(t.text); int ln = t.line; P++;
        if (isOp("(")) {
            P++;
            Expr* e = mk(E_CALL, ln); e->name = nm;
            if (!isOp(")")) {
                e->kids.push_back(parseExpr());
                while (isOp(",")) { P++; e->kids.push_back(parseExpr()); }
            }
            expectOp(")");
            return e;
        }
        Expr* e = mk(E_VAR, ln); e->name = nm; return e;
    }
    if (t.type == T_KW && (t.text == "array" || t.text == "len")) {
        bool isArr = (t.text == "array"); int ln = t.line; P++;
        expectOp("(");
        Expr* x = parseExpr();
        expectOp(")");
        Expr* e = mk(isArr ? E_ARRNEW : E_LEN, ln);
        e->kids.push_back(x);
        return e;
    }
    if (isOp("(")) {
        P++;
        Expr* e = parseExpr();
        expectOp(")");
        e->paren = true;
        return e;
    }
    if (isOp("[")) {
        Expr* e = mk(E_ARRLIT, toks[P].line);
        P++;
        if (!isOp("]")) {
            e->kids.push_back(parseExpr());
            while (isOp(",")) { P++; e->kids.push_back(parseExpr()); }
        }
        expectOp("]");
        return e;
    }
    fail();
}

static Expr* parsePostfix() {
    Expr* e = parsePrimary();
    while (isOp("[")) {
        int ln = toks[P].line;
        P++;
        Expr* ix = parseExpr();
        expectOp("]");
        Expr* n = mk(E_INDEX, ln);
        n->kids = {e, ix};
        e = n;
    }
    return e;
}

static Expr* parseUnary() {
    if (isOp("-") || isOp("!")) {
        OpC op = isOp("-") ? O_NEG : O_NOT;
        int ln = toks[P].line;
        P++;
        Expr* x = parseUnary();
        Expr* e = mk(E_UNARY, ln);
        e->op = op;
        e->kids = {x};
        return e;
    }
    return parsePostfix();
}

static Expr* parseProd() {
    Expr* l = parseUnary();
    while (isOp("*") || isOp("/") || isOp("%")) {
        OpC op = isOp("*") ? O_MUL : (isOp("/") ? O_DIV : O_MOD);
        int ln = toks[P].line; P++;
        Expr* r = parseUnary();
        l = mkBin(op, ln, l, r);
    }
    return l;
}

static Expr* parseSum() {
    Expr* l = parseProd();
    while (isOp("+") || isOp("-")) {
        OpC op = isOp("+") ? O_ADD : O_SUB;
        int ln = toks[P].line; P++;
        Expr* r = parseProd();
        l = mkBin(op, ln, l, r);
    }
    return l;
}

static Expr* parseRel() {
    Expr* l = parseSum();
    if (isOp("<") || isOp("<=") || isOp(">") || isOp(">=")) {
        OpC op = isOp("<") ? O_LT : isOp("<=") ? O_LE : isOp(">") ? O_GT : O_GE;
        int ln = toks[P].line; P++;
        Expr* r = parseSum();
        l = mkBin(op, ln, l, r);
    }
    return l;
}

static Expr* parseEq() {
    Expr* l = parseRel();
    if (isOp("==") || isOp("!=")) {
        OpC op = isOp("==") ? O_EQ : O_NE;
        int ln = toks[P].line; P++;
        Expr* r = parseRel();
        l = mkBin(op, ln, l, r);
    }
    return l;
}

static Expr* parseAnd() {
    Expr* l = parseEq();
    while (isOp("&&")) {
        int ln = toks[P].line; P++;
        Expr* r = parseEq();
        l = mkBin(O_AND, ln, l, r);
    }
    return l;
}

static Expr* parseExpr() {
    Expr* l = parseAnd();
    while (isOp("||")) {
        int ln = toks[P].line; P++;
        Expr* r = parseAnd();
        l = mkBin(O_OR, ln, l, r);
    }
    return l;
}

static bool isTarget(Expr* e) {
    while (true) {
        if (e->paren) return false;
        if (e->kind == E_VAR) return true;
        if (e->kind == E_INDEX) e = e->kids[0];
        else return false;
    }
}

static Stmt* parseStmt();

static vector<Stmt*> parseBlockBody() {
    expectOp("{");
    vector<Stmt*> v;
    while (!isOp("}")) v.push_back(parseStmt());
    P++;
    return v;
}

static vector<Stmt*> parseScopedBlock() {
    decl.emplace_back();
    vector<Stmt*> b = parseBlockBody();
    decl.pop_back();
    return b;
}

static Stmt* parseIf() {
    Stmt* s = new Stmt();
    s->kind = S_IF;
    s->line = toks[P].line;
    P++;
    expectOp("(");
    s->e = parseExpr();
    expectOp(")");
    s->body = parseScopedBlock();
    if (isKw("else")) {
        P++;
        s->hasElse = true;
        if (isKw("if")) s->elseBody.push_back(parseIf());
        else s->elseBody = parseScopedBlock();
    }
    return s;
}

static Stmt* parseWhile() {
    Stmt* s = new Stmt();
    s->kind = S_WHILE;
    s->line = toks[P].line;
    P++;
    expectOp("(");
    s->e = parseExpr();
    expectOp(")");
    loopDepth++;
    s->body = parseScopedBlock();
    loopDepth--;
    return s;
}

static Stmt* parseStmt() {
    if (toks[P].type == T_KW) {
        const string kw = toks[P].text;
        if (kw == "let") {
            P++;
            if (toks[P].type != T_ID) fail();
            int nm = intern(toks[P].text);
            if (decl.back().count(nm)) fail();
            decl.back().insert(nm);
            P++;
            expectOp("=");
            Stmt* s = new Stmt();
            s->kind = S_LET;
            s->name = nm;
            s->e = parseExpr();
            expectOp(";");
            return s;
        }
        if (kw == "print") {
            P++;
            Stmt* s = new Stmt();
            s->kind = S_PRINT;
            s->e = parseExpr();
            expectOp(";");
            return s;
        }
        if (kw == "if") return parseIf();
        if (kw == "while") return parseWhile();
        if (kw == "break") {
            if (loopDepth == 0) fail();
            P++;
            expectOp(";");
            Stmt* s = new Stmt(); s->kind = S_BREAK; return s;
        }
        if (kw == "continue") {
            if (loopDepth == 0) fail();
            P++;
            expectOp(";");
            Stmt* s = new Stmt(); s->kind = S_CONTINUE; return s;
        }
        if (kw == "return") {
            if (!inFunc) fail();
            P++;
            Stmt* s = new Stmt();
            s->kind = S_RETURN;
            if (!isOp(";")) s->e = parseExpr();
            expectOp(";");
            return s;
        }
    }
    if (isOp("{")) {
        Stmt* s = new Stmt();
        s->kind = S_BLOCK;
        s->body = parseScopedBlock();
        return s;
    }
    Expr* e = parseExpr();
    if (isOp("=")) {
        if (!isTarget(e)) fail();
        P++;
        Stmt* s = new Stmt();
        s->kind = S_ASSIGN;
        vector<Expr*> chain;
        Expr* node = e;
        while (node->kind == E_INDEX) { chain.push_back(node); node = node->kids[0]; }
        s->name = node->name;
        s->line = node->line;
        for (int j = (int)chain.size() - 1; j >= 0; --j) {
            s->idx.push_back(chain[j]->kids[1]);
            s->idxLines.push_back(chain[j]->line);
        }
        s->e = parseExpr();
        expectOp(";");
        return s;
    }
    expectOp(";");
    Stmt* s = new Stmt();
    s->kind = S_EXPR;
    s->e = e;
    return s;
}

static void parseFunc() {
    P++;  // fn
    if (toks[P].type != T_ID) fail();
    int nm = intern(toks[P].text);
    if (funcs.count(nm)) fail();
    Func* f = new Func();
    f->name = nm;
    funcs[nm] = f;
    P++;
    expectOp("(");
    set<int> ps;
    if (toks[P].type == T_ID) {
        while (true) {
            if (toks[P].type != T_ID) fail();
            int pid = intern(toks[P].text);
            if (ps.count(pid)) fail();
            ps.insert(pid);
            f->params.push_back(pid);
            P++;
            if (isOp(",")) { P++; continue; }
            break;
        }
    }
    expectOp(")");
    decl.push_back(ps);
    int savedLoop = loopDepth;
    bool savedIn = inFunc;
    loopDepth = 0;
    inFunc = true;
    f->body = parseBlockBody();
    loopDepth = savedLoop;
    inFunc = savedIn;
    decl.pop_back();
}

// ---------------- Runtime ----------------

struct Arr;
struct Value { bool isArr = false; long long n = 0; shared_ptr<Arr> a; };
struct Arr { vector<Value> items; };

enum Flow { F_NORM, F_BRK, F_CONT, F_RET };

static vector<pair<int, Value>> vars;
static size_t frameBase = 0;
static int callDepth = 0;
static Value retVal;
static string outBuf;

[[noreturn]] static void rt(int line, const char* kind) { throw RtErr{line, kind}; }
static Value mkInt(long long v) { Value x; x.n = v; return x; }
static Value mkArr(shared_ptr<Arr> a) { Value x; x.isArr = true; x.a = std::move(a); return x; }

static Value indexVal(const Value& b, const Value& ix, int line) {
    if (!b.isArr || ix.isArr) rt(line, "type error");
    if (ix.n < 0 || ix.n >= (long long)b.a->items.size()) rt(line, "index out of range");
    return b.a->items[(size_t)ix.n];
}

static size_t findVar(int name, int line) {
    for (size_t i = vars.size(); i-- > frameBase;) {
        if (vars[i].first == name) return i;
    }
    rt(line, "undefined variable");
}

static void printVal(const Value& v, vector<const Arr*>& stk) {
    if (!v.isArr) { outBuf += to_string(v.n); return; }
    for (const Arr* p : stk) if (p == v.a.get()) { outBuf += "[...]"; return; }
    outBuf += '[';
    stk.push_back(v.a.get());
    for (size_t i = 0; i < v.a->items.size(); i++) {
        if (i) outBuf += ", ";
        printVal(v.a->items[i], stk);
    }
    stk.pop_back();
    outBuf += ']';
}

static Value eval(Expr* e);
static Flow execList(const vector<Stmt*>& v);

static Value callFunc(Func* f, vector<Value>& args) {
    callDepth++;
    size_t savedBase = frameBase;
    size_t savedSize = vars.size();
    frameBase = savedSize;
    for (size_t i = 0; i < args.size(); i++) vars.push_back({f->params[i], args[i]});
    Flow fl = execList(f->body);
    Value result = mkInt(0);
    if (fl == F_RET) result = retVal;
    vars.resize(savedSize);
    frameBase = savedBase;
    callDepth--;
    return result;
}

static Value evalBin(Expr* e) {
    int ln = e->line;
    if (e->op == O_AND) {
        Value l = eval(e->kids[0]);
        if (l.isArr) rt(ln, "type error");
        if (l.n == 0) return mkInt(0);
        Value r = eval(e->kids[1]);
        if (r.isArr) rt(ln, "type error");
        return mkInt(r.n != 0);
    }
    if (e->op == O_OR) {
        Value l = eval(e->kids[0]);
        if (l.isArr) rt(ln, "type error");
        if (l.n != 0) return mkInt(1);
        Value r = eval(e->kids[1]);
        if (r.isArr) rt(ln, "type error");
        return mkInt(r.n != 0);
    }
    Value l = eval(e->kids[0]);
    Value r = eval(e->kids[1]);
    if (e->op == O_EQ || e->op == O_NE) {
        if (l.isArr != r.isArr) rt(ln, "type error");
        bool eq = l.isArr ? (l.a == r.a) : (l.n == r.n);
        return mkInt((e->op == O_EQ) == eq);
    }
    if (l.isArr || r.isArr) rt(ln, "type error");
    long long a = l.n, b = r.n, res = 0;
    switch (e->op) {
        case O_LT: return mkInt(a < b);
        case O_LE: return mkInt(a <= b);
        case O_GT: return mkInt(a > b);
        case O_GE: return mkInt(a >= b);
        case O_ADD:
            if (__builtin_add_overflow(a, b, &res)) rt(ln, "overflow");
            return mkInt(res);
        case O_SUB:
            if (__builtin_sub_overflow(a, b, &res)) rt(ln, "overflow");
            return mkInt(res);
        case O_MUL:
            if (__builtin_mul_overflow(a, b, &res)) rt(ln, "overflow");
            return mkInt(res);
        case O_DIV:
        case O_MOD:
            if (b == 0) rt(ln, "division by zero");
            if (a == LLONG_MIN && b == -1) {
                if (e->op == O_DIV) rt(ln, "overflow");
                return mkInt(0);
            }
            return mkInt(e->op == O_DIV ? a / b : a % b);
        default:
            return mkInt(0);
    }
}

static Value eval(Expr* e) {
    switch (e->kind) {
        case E_INT: return mkInt(e->val);
        case E_VAR: {
            size_t p = findVar(e->name, e->line);
            return vars[p].second;
        }
        case E_INDEX: {
            Value b = eval(e->kids[0]);
            Value ix = eval(e->kids[1]);
            return indexVal(b, ix, e->line);
        }
        case E_ARRLIT: {
            auto arr = make_shared<Arr>();
            for (Expr* k : e->kids) {
                Value v = eval(k);
                arr->items.push_back(v);
            }
            return mkArr(arr);
        }
        case E_ARRNEW: {
            Value n = eval(e->kids[0]);
            if (n.isArr) rt(e->line, "type error");
            if (n.n < 0) rt(e->line, "negative size");
            auto arr = make_shared<Arr>();
            arr->items.resize((size_t)n.n);
            return mkArr(arr);
        }
        case E_LEN: {
            Value v = eval(e->kids[0]);
            if (!v.isArr) rt(e->line, "type error");
            return mkInt((long long)v.a->items.size());
        }
        case E_CALL: {
            Func* f = nullptr;
            auto it = funcs.find(e->name);
            if (it != funcs.end()) f = it->second;
            if (!f) rt(e->line, "undefined function");
            if (e->kids.size() != f->params.size()) rt(e->line, "wrong argument count");
            vector<Value> args;
            for (Expr* k : e->kids) args.push_back(eval(k));
            if (callDepth >= 1000) rt(e->line, "stack overflow");
            return callFunc(f, args);
        }
        case E_UNARY: {
            Value v = eval(e->kids[0]);
            if (v.isArr) rt(e->line, "type error");
            if (e->op == O_NEG) {
                if (v.n == LLONG_MIN) rt(e->line, "overflow");
                return mkInt(-v.n);
            }
            return mkInt(v.n == 0);
        }
        case E_BIN:
            return evalBin(e);
    }
    return mkInt(0);
}

static Flow exec(Stmt* s);

static Flow execList(const vector<Stmt*>& v) {
    size_t mark = vars.size();
    Flow res = F_NORM;
    for (Stmt* s : v) {
        Flow f = exec(s);
        if (f != F_NORM) { res = f; break; }
    }
    vars.resize(mark);
    return res;
}

static Flow exec(Stmt* s) {
    switch (s->kind) {
        case S_LET: {
            Value v = eval(s->e);
            vars.push_back({s->name, v});
            return F_NORM;
        }
        case S_ASSIGN: {
            size_t p = findVar(s->name, s->line);
            if (s->idx.empty()) {
                Value v = eval(s->e);
                vars[p].second = v;
                return F_NORM;
            }
            Value cur = vars[p].second;
            size_t k = s->idx.size();
            for (size_t i = 0; i + 1 < k; i++) {
                Value ix = eval(s->idx[i]);
                cur = indexVal(cur, ix, s->idxLines[i]);
            }
            Value ik = eval(s->idx[k - 1]);
            Value v = eval(s->e);
            int ln = s->idxLines[k - 1];
            if (!cur.isArr || ik.isArr) rt(ln, "type error");
            if (ik.n < 0 || ik.n >= (long long)cur.a->items.size()) rt(ln, "index out of range");
            cur.a->items[(size_t)ik.n] = v;
            return F_NORM;
        }
        case S_EXPR: {
            eval(s->e);
            return F_NORM;
        }
        case S_PRINT: {
            Value v = eval(s->e);
            vector<const Arr*> stk;
            printVal(v, stk);
            outBuf += '\n';
            return F_NORM;
        }
        case S_IF: {
            Value c = eval(s->e);
            if (c.isArr) rt(s->line, "type error");
            if (c.n != 0) return execList(s->body);
            if (s->hasElse) return execList(s->elseBody);
            return F_NORM;
        }
        case S_WHILE: {
            while (true) {
                Value c = eval(s->e);
                if (c.isArr) rt(s->line, "type error");
                if (c.n == 0) break;
                Flow f = execList(s->body);
                if (f == F_BRK) break;
                if (f == F_RET) return f;
            }
            return F_NORM;
        }
        case S_BREAK: return F_BRK;
        case S_CONTINUE: return F_CONT;
        case S_RETURN: {
            if (s->e) retVal = eval(s->e);
            else retVal = mkInt(0);
            return F_RET;
        }
        case S_BLOCK:
            return execList(s->body);
    }
    return F_NORM;
}

int main() {
    struct rlimit rl;
    if (getrlimit(RLIMIT_STACK, &rl) == 0) {
        rlim_t want = (rlim_t)256 * 1024 * 1024;
        if (rl.rlim_cur != RLIM_INFINITY && rl.rlim_cur < want) {
            rlim_t nw = want;
            if (rl.rlim_max != RLIM_INFINITY && rl.rlim_max < nw) nw = rl.rlim_max;
            if (nw > rl.rlim_cur) {
                rl.rlim_cur = nw;
                setrlimit(RLIMIT_STACK, &rl);
            }
        }
    }

    string src;
    {
        char buf[65536];
        size_t r;
        while ((r = fread(buf, 1, sizeof buf, stdin)) > 0) src.append(buf, r);
    }

    vector<Stmt*> top;
    try {
        lexAll(src);
        decl.emplace_back();
        while (toks[P].type != T_END) {
            if (isKw("fn")) parseFunc();
            else top.push_back(parseStmt());
        }
    } catch (SyntaxErr& e) {
        printf("SYNTAX ERROR line %d\n", e.line);
        return 0;
    }

    try {
        for (Stmt* s : top) exec(s);
    } catch (RtErr& e) {
        fwrite(outBuf.data(), 1, outBuf.size(), stdout);
        printf("RUNTIME ERROR line %d: %s\n", e.line, e.kind);
        return 0;
    }
    fwrite(outBuf.data(), 1, outBuf.size(), stdout);
    return 0;
}
```