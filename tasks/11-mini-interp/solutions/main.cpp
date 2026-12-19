// Mini interpreter
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <map>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>
#include <pthread.h>

using namespace std;
typedef long long ll;

// ---------------- Lexer ----------------
enum TKind { K_INT, K_IDENT, K_KW, K_OP, K_INVALID, K_END };
struct Tok {
    TKind kind;
    string s;
    ll v = 0;
    int line;
};

static const set<string> KEYWORDS = {"fn", "let", "if", "else", "while", "break", "continue",
                                     "return", "print", "array", "len"};

static vector<Tok> lexAll(const string& src) {
    vector<Tok> toks;
    size_t i = 0, n = src.size();
    int line = 1;
    while (i < n) {
        char c = src[i];
        if (c == '\n') { line++; i++; continue; }
        if (c == ' ' || c == '\t' || c == '\r') { i++; continue; }
        if (c == '#') {
            while (i < n && src[i] != '\n') i++;
            continue;
        }
        Tok t;
        t.line = line;
        if (isdigit((unsigned char)c)) {
            size_t j = i;
            bool over = false;
            unsigned long long v = 0;
            while (j < n && isdigit((unsigned char)src[j])) {
                int d = src[j] - '0';
                if (!over) {
                    if (v > (9223372036854775807ULL - d) / 10) over = true;
                    else v = v * 10 + d;
                }
                j++;
            }
            if (over) { t.kind = K_INVALID; }
            else { t.kind = K_INT; t.v = (ll)v; }
            t.s = src.substr(i, j - i);
            i = j;
            toks.push_back(t);
            continue;
        }
        if (isalpha((unsigned char)c) || c == '_') {
            size_t j = i;
            while (j < n && (isalnum((unsigned char)src[j]) || src[j] == '_')) j++;
            t.s = src.substr(i, j - i);
            t.kind = KEYWORDS.count(t.s) ? K_KW : K_IDENT;
            i = j;
            toks.push_back(t);
            continue;
        }
        // operators
        string two = (i + 1 < n) ? src.substr(i, 2) : string();
        if (two == "==" || two == "!=" || two == "<=" || two == ">=" || two == "&&" || two == "||") {
            t.kind = K_OP; t.s = two; i += 2; toks.push_back(t); continue;
        }
        static const string singles = "+-*/%<>!=()[]{},;";
        if (singles.find(c) != string::npos) {
            t.kind = K_OP; t.s = string(1, c); i++; toks.push_back(t); continue;
        }
        t.kind = K_INVALID; t.s = string(1, c); i++;
        toks.push_back(t);
    }
    Tok e;
    e.kind = K_END;
    e.line = toks.empty() ? 1 : toks.back().line;
    toks.push_back(e);
    return toks;
}

// ---------------- AST ----------------
enum EK { E_INT, E_VAR, E_CALL, E_ARRAYNEW, E_LEN, E_LIST, E_INDEX, E_NEG, E_NOT, E_BIN, E_AND, E_OR };
struct FuncDef;
struct Expr {
    EK k;
    int line = 0;
    ll val = 0;
    int name = -1;   // var name / call name id
    string op;
    int opc = 0;
    vector<Expr*> ch;
    FuncDef* fn = nullptr; // resolved callee
    string fname;
};

enum SK { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };
struct Stmt {
    SK k;
    int line = 0;
    int name = -1;
    int nameLine = 0;
    Expr* e = nullptr;            // value / condition
    vector<Expr*> idx;            // indexes of assignment target
    int lastBracketLine = 0;
    vector<int> idxLines;         // line of each '[' of the target
    vector<Stmt*> body;           // block / then
    vector<Stmt*> elseBody;       // else
    bool hasElse = false;
};

struct FuncDef {
    string name;
    vector<int> params;
    vector<Stmt*> body;
};

// ---------------- Parser ----------------
struct SynErr { int idx; };

struct Parser {
    vector<Tok>& t;
    size_t p = 0;
    unordered_map<string, int>& names;
    map<string, FuncDef*>& funcs;
    vector<Expr*> calls;
    int loopDepth = 0;
    bool inFunc = false;
    vector<set<int>> scopes;

    Parser(vector<Tok>& toks, unordered_map<string, int>& nm, map<string, FuncDef*>& f)
        : t(toks), names(nm), funcs(f) {}

    int intern(const string& s) {
        auto it = names.find(s);
        if (it != names.end()) return it->second;
        int id = (int)names.size();
        names[s] = id;
        return id;
    }
    [[noreturn]] void fail() { throw SynErr{(int)p}; }
    const Tok& cur() { return t[p]; }
    bool isOp(const char* s) { return t[p].kind == K_OP && t[p].s == s; }
    bool isKw(const char* s) { return t[p].kind == K_KW && t[p].s == s; }
    void expectOp(const char* s) { if (!isOp(s)) fail(); p++; }
    void expectKw(const char* s) { if (!isKw(s)) fail(); p++; }
    int expectIdent() { if (t[p].kind != K_IDENT) fail(); return (int)p++; }

    void parseProgram(vector<Stmt*>& top) {
        scopes.push_back({});
        while (t[p].kind != K_END) {
            if (isKw("fn")) parseFunc();
            else top.push_back(parseStmt());
        }
    }

    void parseFunc() {
        p++;
        int ni = expectIdent();
        const string& nm = t[ni].s;
        if (funcs.count(nm)) { p = ni; fail(); }
        FuncDef* f = new FuncDef();
        f->name = nm;
        funcs[nm] = f;
        expectOp("(");
        set<int> pset;
        if (!isOp(")")) {
            while (true) {
                int pi = expectIdent();
                int id = intern(t[pi].s);
                if (pset.count(id)) { p = pi; fail(); }
                pset.insert(id);
                f->params.push_back(id);
                if (isOp(",")) { p++; continue; }
                break;
            }
        }
        expectOp(")");
        bool sv = inFunc; int sl = loopDepth;
        inFunc = true; loopDepth = 0;
        parseBlock(f->body, &pset);
        inFunc = sv; loopDepth = sl;
    }

    void parseBlock(vector<Stmt*>& out, set<int>* pre = nullptr) {
        expectOp("{");
        scopes.push_back(pre ? *pre : set<int>());
        while (!isOp("}")) {
            if (t[p].kind == K_END) fail();
            out.push_back(parseStmt());
        }
        p++;
        scopes.pop_back();
    }

    Stmt* parseIf() {
        Stmt* s = new Stmt();
        s->k = S_IF;
        s->line = t[p].line;
        p++;
        expectOp("(");
        s->e = parseExpr();
        expectOp(")");
        parseBlock(s->body);
        if (isKw("else")) {
            p++;
            s->hasElse = true;
            if (isKw("if")) s->elseBody.push_back(parseIf());
            else parseBlock(s->elseBody);
        }
        return s;
    }

    Stmt* parseStmt() {
        Stmt* s = new Stmt();
        const Tok& tk = t[p];
        s->line = tk.line;
        if (tk.kind == K_KW) {
            if (tk.s == "let") {
                p++;
                int ni = expectIdent();
                int id = intern(t[ni].s);
                if (scopes.back().count(id)) { p = ni; fail(); }
                scopes.back().insert(id);
                s->k = S_LET; s->name = id; s->nameLine = t[ni].line;
                expectOp("=");
                s->e = parseExpr();
                expectOp(";");
                return s;
            }
            if (tk.s == "print") {
                p++;
                s->k = S_PRINT;
                s->e = parseExpr();
                expectOp(";");
                return s;
            }
            if (tk.s == "if") { delete s; return parseIf(); }
            if (tk.s == "while") {
                p++;
                s->k = S_WHILE;
                expectOp("(");
                s->e = parseExpr();
                expectOp(")");
                loopDepth++;
                parseBlock(s->body);
                loopDepth--;
                return s;
            }
            if (tk.s == "break" || tk.s == "continue") {
                if (loopDepth == 0) fail();
                s->k = tk.s == "break" ? S_BREAK : S_CONTINUE;
                p++;
                expectOp(";");
                return s;
            }
            if (tk.s == "return") {
                if (!inFunc) fail();
                p++;
                s->k = S_RETURN;
                if (!isOp(";")) s->e = parseExpr();
                expectOp(";");
                return s;
            }
        }
        if (tk.kind == K_OP && tk.s == "{") {
            s->k = S_BLOCK;
            parseBlock(s->body);
            return s;
        }
        bool startsIdent = tk.kind == K_IDENT;
        Expr* e = parseExpr();
        if (isOp("=") && startsIdent) {
            // check target shape
            Expr* r = e;
            vector<Expr*> idx;
            vector<int> lines;
            while (r->k == E_INDEX) { idx.push_back(r->ch[1]); lines.push_back(r->line); r = r->ch[0]; }
            if (r->k == E_VAR) {
                p++;
                s->k = S_ASSIGN;
                s->name = r->name;
                s->nameLine = r->line;
                s->idx.assign(idx.rbegin(), idx.rend());
                s->idxLines.assign(lines.rbegin(), lines.rend());
                if (!lines.empty()) s->lastBracketLine = lines.front();
                s->e = parseExpr();
                expectOp(";");
                return s;
            }
        }
        s->k = S_EXPR;
        s->e = e;
        expectOp(";");
        return s;
    }

    Expr* mk(EK k, int line) { Expr* e = new Expr(); e->k = k; e->line = line; return e; }

    Expr* parseExpr() {
        Expr* l = parseAnd();
        while (isOp("||")) {
            Expr* e = mk(E_OR, t[p].line); p++;
            e->ch = {l, parseAnd()};
            l = e;
        }
        return l;
    }
    Expr* parseAnd() {
        Expr* l = parseEq();
        while (isOp("&&")) {
            Expr* e = mk(E_AND, t[p].line); p++;
            e->ch = {l, parseEq()};
            l = e;
        }
        return l;
    }
    Expr* bin(Expr* l, Expr* r, const string& op, int line) {
        Expr* e = mk(E_BIN, line);
        e->op = op;
        e->ch = {l, r};
        if (op == "+") e->opc = 1; else if (op == "-") e->opc = 2; else if (op == "*") e->opc = 3;
        else if (op == "/") e->opc = 4; else if (op == "%") e->opc = 5; else if (op == "==") e->opc = 6;
        else if (op == "!=") e->opc = 7; else if (op == "<") e->opc = 8; else if (op == "<=") e->opc = 9;
        else if (op == ">") e->opc = 10; else if (op == ">=") e->opc = 11;
        return e;
    }
    Expr* parseEq() {
        Expr* l = parseRel();
        if (isOp("==") || isOp("!=")) {
            string op = t[p].s; int line = t[p].line; p++;
            Expr* r = parseRel();
            l = bin(l, r, op, line);
        }
        return l;
    }
    Expr* parseRel() {
        Expr* l = parseSum();
        if (isOp("<") || isOp("<=") || isOp(">") || isOp(">=")) {
            string op = t[p].s; int line = t[p].line; p++;
            Expr* r = parseSum();
            l = bin(l, r, op, line);
        }
        return l;
    }
    Expr* parseSum() {
        Expr* l = parseProd();
        while (isOp("+") || isOp("-")) {
            string op = t[p].s; int line = t[p].line; p++;
            Expr* r = parseProd();
            l = bin(l, r, op, line);
        }
        return l;
    }
    Expr* parseProd() {
        Expr* l = parseUnary();
        while (isOp("*") || isOp("/") || isOp("%")) {
            string op = t[p].s; int line = t[p].line; p++;
            Expr* r = parseUnary();
            l = bin(l, r, op, line);
        }
        return l;
    }
    Expr* parseUnary() {
        if (isOp("-") || isOp("!")) {
            Expr* e = mk(isOp("-") ? E_NEG : E_NOT, t[p].line); p++;
            e->ch = {parseUnary()};
            return e;
        }
        return parsePostfix();
    }
    Expr* parsePostfix() {
        Expr* e = parsePrimary();
        while (isOp("[")) {
            Expr* x = mk(E_INDEX, t[p].line); p++;
            Expr* i = parseExpr();
            expectOp("]");
            x->ch = {e, i};
            e = x;
        }
        return e;
    }
    void parseArgs(vector<Expr*>& out, const char* close) {
        if (isOp(close)) { p++; return; }
        out.push_back(parseExpr());
        while (isOp(",")) { p++; out.push_back(parseExpr()); }
        expectOp(close);
    }
    Expr* parsePrimary() {
        const Tok& tk = t[p];
        if (tk.kind == K_INT) { Expr* e = mk(E_INT, tk.line); e->val = tk.v; p++; return e; }
        if (tk.kind == K_IDENT) {
            p++;
            if (isOp("(")) {
                Expr* e = mk(E_CALL, tk.line);
                e->fname = tk.s;
                p++;
                parseArgs(e->ch, ")");
                calls.push_back(e);
                return e;
            }
            Expr* e = mk(E_VAR, tk.line);
            e->name = intern(tk.s);
            return e;
        }
        if (tk.kind == K_KW && (tk.s == "array" || tk.s == "len")) {
            Expr* e = mk(tk.s == "array" ? E_ARRAYNEW : E_LEN, tk.line);
            p++;
            expectOp("(");
            e->ch = {parseExpr()};
            expectOp(")");
            return e;
        }
        if (tk.kind == K_OP && tk.s == "(") {
            p++;
            Expr* e = parseExpr();
            expectOp(")");
            return e;
        }
        if (tk.kind == K_OP && tk.s == "[") {
            Expr* e = mk(E_LIST, tk.line);
            p++;
            parseArgs(e->ch, "]");
            return e;
        }
        fail();
    }
};

// ---------------- Runtime ----------------
struct Arr;
struct Value {
    Arr* a = nullptr;
    ll i = 0;
};
struct Arr { vector<Value> v; };

struct RtErr { int line; const char* kind; };

static string out;

struct Frame {
    vector<pair<int, Value>> vars;
};

enum Flow { F_NORMAL, F_BREAK, F_CONTINUE, F_RETURN };

struct Interp {
    int depth = 0;
    Value retVal;

    [[noreturn]] void err(int line, const char* k) { throw RtErr{line, k}; }

    Value* lookup(Frame& f, int name) {
        for (size_t i = f.vars.size(); i-- > 0;)
            if (f.vars[i].first == name) return &f.vars[i].second;
        return nullptr;
    }

    Value index(Value a, Value i, int line) {
        if (!a.a || i.a) err(line, "type error");
        if (i.i < 0 || i.i >= (ll)a.a->v.size()) err(line, "index out of range");
        return a.a->v[i.i];
    }

    Value eval(Expr* e, Frame& f) {
        switch (e->k) {
        case E_INT: { Value v; v.i = e->val; return v; }
        case E_VAR: {
            Value* v = lookup(f, e->name);
            if (!v) err(e->line, "undefined variable");
            return *v;
        }
        case E_CALL: {
            FuncDef* fd = e->fn;
            if (!fd) err(e->line, "undefined function");
            if (fd->params.size() != e->ch.size()) err(e->line, "wrong argument count");
            Frame nf;
            nf.vars.reserve(8);
            vector<Value> args;
            args.reserve(e->ch.size());
            for (Expr* a : e->ch) args.push_back(eval(a, f));
            if (depth >= 1000) err(e->line, "stack overflow");
            for (size_t i = 0; i < args.size(); i++) nf.vars.push_back({fd->params[i], args[i]});
            depth++;
            Flow fl = execList(fd->body, nf);
            depth--;
            Value r;
            if (fl == F_RETURN) r = retVal;
            return r;
        }
        case E_ARRAYNEW: {
            Value v = eval(e->ch[0], f);
            if (v.a) err(e->line, "type error");
            if (v.i < 0) err(e->line, "negative size");
            Value r; r.a = new Arr(); r.a->v.resize(v.i);
            return r;
        }
        case E_LEN: {
            Value v = eval(e->ch[0], f);
            if (!v.a) err(e->line, "type error");
            Value r; r.i = (ll)v.a->v.size();
            return r;
        }
        case E_LIST: {
            Value r; r.a = new Arr();
            r.a->v.reserve(e->ch.size());
            for (Expr* c : e->ch) r.a->v.push_back(eval(c, f));
            return r;
        }
        case E_INDEX: {
            Value a = eval(e->ch[0], f);
            Value i = eval(e->ch[1], f);
            return index(a, i, e->line);
        }
        case E_NEG: {
            Value a = eval(e->ch[0], f);
            if (a.a) err(e->line, "type error");
            if (a.i == INT64_MIN) err(e->line, "overflow");
            Value r; r.i = -a.i; return r;
        }
        case E_NOT: {
            Value a = eval(e->ch[0], f);
            if (a.a) err(e->line, "type error");
            Value r; r.i = a.i == 0; return r;
        }
        case E_AND: {
            Value a = eval(e->ch[0], f);
            if (a.a) err(e->line, "type error");
            Value r;
            if (a.i == 0) return r;
            Value b = eval(e->ch[1], f);
            if (b.a) err(e->line, "type error");
            r.i = b.i != 0; return r;
        }
        case E_OR: {
            Value a = eval(e->ch[0], f);
            if (a.a) err(e->line, "type error");
            Value r;
            if (a.i != 0) { r.i = 1; return r; }
            Value b = eval(e->ch[1], f);
            if (b.a) err(e->line, "type error");
            r.i = b.i != 0; return r;
        }
        case E_BIN: {
            Value a = eval(e->ch[0], f);
            Value b = eval(e->ch[1], f);
            Value r;
            int oc = e->opc;
            if (oc == 6 || oc == 7) {
                if ((a.a == nullptr) != (b.a == nullptr)) err(e->line, "type error");
                bool eq = a.a ? a.a == b.a : a.i == b.i;
                r.i = (oc == 6) ? eq : !eq;
                return r;
            }
            if (a.a || b.a) err(e->line, "type error");
            ll x = a.i, y = b.i;
            switch (oc) {
            case 1: if (__builtin_add_overflow(x, y, &r.i)) err(e->line, "overflow"); break;
            case 2: if (__builtin_sub_overflow(x, y, &r.i)) err(e->line, "overflow"); break;
            case 3: if (__builtin_mul_overflow(x, y, &r.i)) err(e->line, "overflow"); break;
            case 4:
                if (y == 0) err(e->line, "division by zero");
                if (x == INT64_MIN && y == -1) err(e->line, "overflow");
                r.i = x / y; break;
            case 5:
                if (y == 0) err(e->line, "division by zero");
                if (y == -1) r.i = 0; else r.i = x % y;
                break;
            case 8: r.i = x < y; break;
            case 9: r.i = x <= y; break;
            case 10: r.i = x > y; break;
            case 11: r.i = x >= y; break;
            }
            return r;
        }
        }
        return Value();
    }

    void printVal(const Value& v, vector<Arr*>& stk) {
        if (!v.a) { out += to_string(v.i); return; }
        out += '[';
        stk.push_back(v.a);
        bool first = true;
        for (const Value& x : v.a->v) {
            if (!first) out += ", ";
            first = false;
            if (x.a) {
                bool inProg = false;
                for (Arr* q : stk) if (q == x.a) { inProg = true; break; }
                if (inProg) { out += "[...]"; continue; }
            }
            printVal(x, stk);
        }
        stk.pop_back();
        out += ']';
    }

    Flow execList(vector<Stmt*>& ss, Frame& f) {
        for (Stmt* s : ss) {
            Flow fl = exec(s, f);
            if (fl != F_NORMAL) return fl;
        }
        return F_NORMAL;
    }

    Flow execBlock(vector<Stmt*>& ss, Frame& f) {
        size_t mark = f.vars.size();
        Flow fl = execList(ss, f);
        f.vars.resize(mark);
        return fl;
    }

    Flow exec(Stmt* s, Frame& f) {
        switch (s->k) {
        case S_LET: {
            Value v = eval(s->e, f);
            f.vars.push_back({s->name, v});
            return F_NORMAL;
        }
        case S_ASSIGN: {
            Value* var = lookup(f, s->name);
            if (!var) err(s->nameLine, "undefined variable");
            if (s->idx.empty()) {
                Value v = eval(s->e, f);
                *var = v;
                return F_NORMAL;
            }
            Value cur = *var;
            size_t k = s->idx.size();
            for (size_t j = 0; j + 1 < k; j++) {
                Value iv = eval(s->idx[j], f);
                cur = index(cur, iv, s->idxLines[j]);
            }
            Value ik = eval(s->idx[k - 1], f);
            Value v = eval(s->e, f);
            int ln = s->lastBracketLine;
            if (!cur.a || ik.a) err(ln, "type error");
            if (ik.i < 0 || ik.i >= (ll)cur.a->v.size()) err(ln, "index out of range");
            cur.a->v[ik.i] = v;
            return F_NORMAL;
        }
        case S_EXPR: eval(s->e, f); return F_NORMAL;
        case S_PRINT: {
            Value v = eval(s->e, f);
            vector<Arr*> stk;
            printVal(v, stk);
            out += '\n';
            return F_NORMAL;
        }
        case S_IF: {
            Value c = eval(s->e, f);
            if (c.a) err(s->line, "type error");
            if (c.i != 0) return execBlock(s->body, f);
            if (s->hasElse) return execBlock(s->elseBody, f);
            return F_NORMAL;
        }
        case S_WHILE: {
            while (true) {
                Value c = eval(s->e, f);
                if (c.a) err(s->line, "type error");
                if (c.i == 0) break;
                Flow fl = execBlock(s->body, f);
                if (fl == F_BREAK) break;
                if (fl == F_RETURN) return fl;
            }
            return F_NORMAL;
        }
        case S_BREAK: return F_BREAK;
        case S_CONTINUE: return F_CONTINUE;
        case S_RETURN: {
            Value r;
            if (s->e) r = eval(s->e, f);
            retVal = r;
            return F_RETURN;
        }
        case S_BLOCK: return execBlock(s->body, f);
        }
        return F_NORMAL;
    }
};

static string src;

static void* runAll(void*) {
    vector<Tok> toks = lexAll(src);
    unordered_map<string, int> names;
    map<string, FuncDef*> funcs;
    Parser ps(toks, names, funcs);
    vector<Stmt*> top;
    try {
        ps.parseProgram(top);
    } catch (SynErr& e) {
        printf("SYNTAX ERROR line %d\n", toks[e.idx].line);
        return nullptr;
    }
    for (Expr* c : ps.calls) {
        auto it = funcs.find(c->fname);
        c->fn = it == funcs.end() ? nullptr : it->second;
    }
    Interp in;
    Frame topf;
    try {
        in.execList(top, topf);
    } catch (RtErr& e) {
        fwrite(out.data(), 1, out.size(), stdout);
        printf("RUNTIME ERROR line %d: %s\n", e.line, e.kind);
        return nullptr;
    }
    fwrite(out.data(), 1, out.size(), stdout);
    return nullptr;
}

int main() {
    src.assign(istreambuf_iterator<char>(cin), istreambuf_iterator<char>());
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, (size_t)1 << 30);
    pthread_t th;
    pthread_create(&th, &attr, runAll, nullptr);
    pthread_join(th, nullptr);
    return 0;
}
