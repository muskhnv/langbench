## Approach

The program runs in three phases.

1. **Lexing.** The lexer turns the source into tokens with line numbers. An integer literal above 9223372036854775807 and any character outside the language become `T_BAD` tokens. Every parser state rejects a `T_BAD` token, so the first bad token is the error token.

2. **Parsing.** A recursive-descent parser builds the AST and checks the static rules as it goes. Each check fails at the token that breaks it: a `break` or `continue` outside a loop, a `return` outside a function, a duplicate function name, a duplicate parameter, or a `let` that repeats a name in the same block. Because the parser stops at the first failing token, that token is the error token. Two cases need care:
   - `expr =` is only accepted when `expr` is an identifier at the start of the statement followed by zero or more indexes. Anything else, such as `(a) = 1` or `a + 1 = 2`, fails at the `=`.
   - A failure at end of input reports the line of the last token.

   Any syntax or static error prints `SYNTAX ERROR line N` and nothing runs.

3. **Execution.** Functions are registered during parsing, so they can be called before their definition. Variables live in one stack of `(name id, value)` pairs, with a base index per call frame. Blocks truncate the stack when they exit, so lookup from the top finds the innermost binding and a function cannot see its caller's variables. Arrays are `shared_ptr` references. Control flow (`break`, `continue`, `return`) is a status code, and runtime errors are C++ exceptions carrying the line and kind. Output is buffered and flushed at the end, so output produced before a runtime error still appears.

I traced the two examples from the statement by hand (line 16 overflow, and the `break` at line 6). I did not compile or run the program.

```cpp
#include <cstdio>
#include <climits>
#include <string>
#include <vector>
#include <unordered_map>
#include <memory>
#include <iostream>
#include <iterator>
#include <algorithm>
#include <utility>
using namespace std;
typedef long long ll;

enum TK { T_INT, T_ID, T_KW, T_OP, T_BAD };
struct Tok {
    TK k;
    string text;
    ll val;
    int id;
    int line;
};

static unordered_map<string, int> g_ids;

static bool isLetter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
static bool isDig(char c) { return c >= '0' && c <= '9'; }

static bool isKeyword(const string& w) {
    static const char* kws[] = {"fn", "let", "if", "else", "while", "break", "continue", "return", "print", "array", "len"};
    for (auto k : kws) if (w == k) return true;
    return false;
}

vector<Tok> lexAll(const string& s) {
    vector<Tok> toks;
    int line = 1;
    size_t i = 0, n = s.size();
    static const char* twoOps[] = {"==", "!=", "<=", ">=", "&&", "||"};
    const string oneOps = "+-*/%<>!=()[]{},;";
    while (i < n) {
        char c = s[i];
        if (c == '\n') { line++; i++; continue; }
        if (c == ' ' || c == '\t' || c == '\r') { i++; continue; }
        if (c == '#') { while (i < n && s[i] != '\n') i++; continue; }
        Tok t;
        t.line = line;
        t.val = 0;
        t.id = -1;
        if (isDig(c)) {
            size_t j = i;
            while (j < n && isDig(s[j])) j++;
            string d = s.substr(i, j - i);
            size_t z = 0;
            while (z + 1 < d.size() && d[z] == '0') z++;
            string dd = d.substr(z);
            bool ok = dd.size() < 19 || (dd.size() == 19 && dd <= string("9223372036854775807"));
            t.text = d;
            if (ok) { t.k = T_INT; t.val = stoll(dd); }
            else t.k = T_BAD;
            i = j;
        } else if (isLetter(c)) {
            size_t j = i;
            while (j < n && (isLetter(s[j]) || isDig(s[j]))) j++;
            t.text = s.substr(i, j - i);
            i = j;
            if (isKeyword(t.text)) t.k = T_KW;
            else {
                t.k = T_ID;
                auto it = g_ids.find(t.text);
                if (it == g_ids.end()) {
                    int nid = (int)g_ids.size();
                    g_ids[t.text] = nid;
                    t.id = nid;
                } else t.id = it->second;
            }
        } else {
            bool done = false;
            if (i + 1 < n) {
                string two = s.substr(i, 2);
                for (auto op : twoOps) {
                    if (two == op) {
                        t.k = T_OP;
                        t.text = two;
                        i += 2;
                        done = true;
                        break;
                    }
                }
            }
            if (!done) {
                if (c != '\0' && oneOps.find(c) != string::npos) {
                    t.k = T_OP;
                } else {
                    t.k = T_BAD;
                }
                t.text = string(1, c);
                i++;
            }
        }
        toks.push_back(t);
    }
    return toks;
}

struct SynErr { int line; };

enum { E_LIT, E_VAR, E_INDEX, E_ARRLIT, E_ARRNEW, E_LEN, E_CALL, E_NEG, E_NOT, E_BIN, E_AND, E_OR };
enum { OP_ADD, OP_SUB, OP_MUL, OP_DIV, OP_MOD, OP_EQ, OP_NE, OP_LT, OP_LE, OP_GT, OP_GE };
enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONT, S_RET, S_BLOCK };
enum St { NORM, BRK, CONT, RET };

struct Expr {
    int kind = 0;
    int line = 0;
    ll val = 0;
    int id = -1;
    int op = 0;
    size_t tokPos = 0;
    Expr* a = nullptr;
    Expr* b = nullptr;
    vector<Expr*> kids;
};

struct Stmt {
    int kind = 0;
    int line = 0;
    int id = -1;
    int varLine = 0;
    Expr* e = nullptr;
    vector<Expr*> idx;
    vector<int> idxLines;
    vector<Stmt*> body;
    Stmt* elseS = nullptr;
};

struct FuncDef {
    int id;
    int line;
    vector<int> params;
    vector<Stmt*> body;
};

unordered_map<int, FuncDef*> funcs;
vector<Stmt*> topStmts;

static Stmt* newStmt(int k, int line) {
    Stmt* s = new Stmt();
    s->kind = k;
    s->line = line;
    return s;
}
static Expr* newExpr(int k, int line) {
    Expr* e = new Expr();
    e->kind = k;
    e->line = line;
    return e;
}
static Expr* newBin(int kind, int op, int line, Expr* a, Expr* b) {
    Expr* e = newExpr(kind, line);
    e->op = op;
    e->a = a;
    e->b = b;
    return e;
}

struct Parser {
    vector<Tok>& T;
    size_t pos = 0;
    vector<vector<int>> frames;
    int loopDepth = 0;
    bool inFunc = false;

    explicit Parser(vector<Tok>& t) : T(t) {}

    [[noreturn]] void fail(size_t p) {
        int line;
        if (T.empty()) line = 1;
        else if (p < T.size()) line = T[p].line;
        else line = T.back().line;
        throw SynErr{line};
    }

    bool isOp(const char* s) const {
        return pos < T.size() && T[pos].k == T_OP && T[pos].text == s;
    }
    bool isKw(const char* s) const {
        return pos < T.size() && T[pos].k == T_KW && T[pos].text == s;
    }
    void expectOp(const char* s) {
        if (!isOp(s)) fail(pos);
        pos++;
    }

    Expr* parseExpr() {
        Expr* l = parseAnd();
        while (isOp("||")) {
            int ln = T[pos].line;
            pos++;
            Expr* r = parseAnd();
            Expr* e = newExpr(E_OR, ln);
            e->a = l;
            e->b = r;
            l = e;
        }
        return l;
    }
    Expr* parseAnd() {
        Expr* l = parseEq();
        while (isOp("&&")) {
            int ln = T[pos].line;
            pos++;
            Expr* r = parseEq();
            Expr* e = newExpr(E_AND, ln);
            e->a = l;
            e->b = r;
            l = e;
        }
        return l;
    }
    Expr* parseEq() {
        Expr* l = parseRel();
        if (isOp("==") || isOp("!=")) {
            int op = isOp("==") ? OP_EQ : OP_NE;
            int ln = T[pos].line;
            pos++;
            Expr* r = parseRel();
            return newBin(E_BIN, op, ln, l, r);
        }
        return l;
    }
    Expr* parseRel() {
        Expr* l = parseSum();
        int op = -1;
        if (isOp("<")) op = OP_LT;
        else if (isOp("<=")) op = OP_LE;
        else if (isOp(">")) op = OP_GT;
        else if (isOp(">=")) op = OP_GE;
        if (op >= 0) {
            int ln = T[pos].line;
            pos++;
            Expr* r = parseSum();
            return newBin(E_BIN, op, ln, l, r);
        }
        return l;
    }
    Expr* parseSum() {
        Expr* l = parseProd();
        while (isOp("+") || isOp("-")) {
            int op = isOp("+") ? OP_ADD : OP_SUB;
            int ln = T[pos].line;
            pos++;
            Expr* r = parseProd();
            l = newBin(E_BIN, op, ln, l, r);
        }
        return l;
    }
    Expr* parseProd() {
        Expr* l = parseUnary();
        while (isOp("*") || isOp("/") || isOp("%")) {
            int op = isOp("*") ? OP_MUL : (isOp("/") ? OP_DIV : OP_MOD);
            int ln = T[pos].line;
            pos++;
            Expr* r = parseUnary();
            l = newBin(E_BIN, op, ln, l, r);
        }
        return l;
    }
    Expr* parseUnary() {
        if (isOp("-")) {
            int ln = T[pos].line;
            pos++;
            Expr* x = parseUnary();
            Expr* e = newExpr(E_NEG, ln);
            e->a = x;
            return e;
        }
        if (isOp("!")) {
            int ln = T[pos].line;
            pos++;
            Expr* x = parseUnary();
            Expr* e = newExpr(E_NOT, ln);
            e->a = x;
            return e;
        }
        return parsePostfix();
    }
    Expr* parsePostfix() {
        Expr* p = parsePrimary();
        while (isOp("[")) {
            int ln = T[pos].line;
            pos++;
            Expr* ix = parseExpr();
            expectOp("]");
            Expr* e = newExpr(E_INDEX, ln);
            e->a = p;
            e->b = ix;
            p = e;
        }
        return p;
    }
    void parseArgsInto(vector<Expr*>& v) {
        v.push_back(parseExpr());
        while (isOp(",")) {
            pos++;
            v.push_back(parseExpr());
        }
    }
    Expr* parsePrimary() {
        if (pos >= T.size()) fail(pos);
        Tok t = T[pos];
        if (t.k == T_INT) {
            pos++;
            Expr* e = newExpr(E_LIT, t.line);
            e->val = t.val;
            return e;
        }
        if (t.k == T_ID) {
            size_t np = pos;
            pos++;
            if (isOp("(")) {
                pos++;
                Expr* c = newExpr(E_CALL, t.line);
                c->id = t.id;
                if (!isOp(")")) parseArgsInto(c->kids);
                expectOp(")");
                return c;
            }
            Expr* v = newExpr(E_VAR, t.line);
            v->id = t.id;
            v->tokPos = np;
            return v;
        }
        if (t.k == T_KW && (t.text == "array" || t.text == "len")) {
            pos++;
            expectOp("(");
            Expr* x = parseExpr();
            expectOp(")");
            Expr* e = newExpr(t.text == "array" ? E_ARRNEW : E_LEN, t.line);
            e->a = x;
            return e;
        }
        if (t.k == T_OP && t.text == "(") {
            pos++;
            Expr* x = parseExpr();
            expectOp(")");
            return x;
        }
        if (t.k == T_OP && t.text == "[") {
            pos++;
            Expr* e = newExpr(E_ARRLIT, t.line);
            if (!isOp("]")) parseArgsInto(e->kids);
            expectOp("]");
            return e;
        }
        fail(pos);
    }

    vector<Stmt*> parseStmtsUntilClose() {
        vector<Stmt*> v;
        while (true) {
            if (pos >= T.size()) fail(pos);
            if (isOp("}")) { pos++; break; }
            v.push_back(parseStatement());
        }
        return v;
    }
    vector<Stmt*> parseBlock() {
        expectOp("{");
        frames.push_back({});
        vector<Stmt*> v = parseStmtsUntilClose();
        frames.pop_back();
        return v;
    }
    Stmt* parseIf() {
        int ln = T[pos].line;
        pos++;
        expectOp("(");
        Expr* c = parseExpr();
        expectOp(")");
        Stmt* s = newStmt(S_IF, ln);
        s->e = c;
        s->body = parseBlock();
        if (isKw("else")) {
            pos++;
            if (isKw("if")) {
                s->elseS = parseIf();
            } else {
                int bl = pos < T.size() ? T[pos].line : ln;
                Stmt* b = newStmt(S_BLOCK, bl);
                b->body = parseBlock();
                s->elseS = b;
            }
        }
        return s;
    }

    Stmt* parseStatement() {
        if (pos >= T.size()) fail(pos);
        size_t start = pos;
        Tok t = T[pos];
        if (t.k == T_KW) {
            const string& w = t.text;
            if (w == "let") {
                pos++;
                if (pos >= T.size() || T[pos].k != T_ID) fail(pos);
                size_t np = pos;
                int id = T[pos].id;
                for (int x : frames.back()) if (x == id) fail(np);
                pos++;
                expectOp("=");
                Expr* e = parseExpr();
                expectOp(";");
                frames.back().push_back(id);
                Stmt* s = newStmt(S_LET, t.line);
                s->id = id;
                s->e = e;
                return s;
            }
            if (w == "print") {
                pos++;
                Expr* e = parseExpr();
                expectOp(";");
                Stmt* s = newStmt(S_PRINT, t.line);
                s->e = e;
                return s;
            }
            if (w == "if") {
                return parseIf();
            }
            if (w == "while") {
                pos++;
                expectOp("(");
                Expr* c = parseExpr();
                expectOp(")");
                loopDepth++;
                vector<Stmt*> body = parseBlock();
                loopDepth--;
                Stmt* s = newStmt(S_WHILE, t.line);
                s->e = c;
                s->body = body;
                return s;
            }
            if (w == "break" || w == "continue") {
                if (loopDepth == 0) fail(pos);
                pos++;
                expectOp(";");
                return newStmt(w == "break" ? S_BREAK : S_CONT, t.line);
            }
            if (w == "return") {
                if (!inFunc) fail(pos);
                pos++;
                Stmt* s = newStmt(S_RET, t.line);
                if (!isOp(";")) s->e = parseExpr();
                expectOp(";");
                return s;
            }
        }
        if (isOp("{")) {
            Stmt* s = newStmt(S_BLOCK, t.line);
            s->body = parseBlock();
            return s;
        }
        Expr* e = parseExpr();
        if (isOp("=")) {
            Expr* root = e;
            vector<Expr*> ix;
            vector<int> il;
            while (root->kind == E_INDEX) {
                ix.push_back(root->b);
                il.push_back(root->line);
                root = root->a;
            }
            if (root->kind != E_VAR || root->tokPos != start) fail(pos);
            reverse(ix.begin(), ix.end());
            reverse(il.begin(), il.end());
            pos++;
            Expr* v = parseExpr();
            expectOp(";");
            Stmt* s = newStmt(S_ASSIGN, root->line);
            s->id = root->id;
            s->varLine = root->line;
            s->idx = ix;
            s->idxLines = il;
            s->e = v;
            return s;
        }
        expectOp(";");
        Stmt* s = newStmt(S_EXPR, t.line);
        s->e = e;
        return s;
    }

    void parseFuncDef() {
        int ln = T[pos].line;
        pos++;
        if (pos >= T.size() || T[pos].k != T_ID) fail(pos);
        size_t np = pos;
        int id = T[pos].id;
        if (funcs.count(id)) fail(np);
        pos++;
        expectOp("(");
        vector<int> params;
        if (!isOp(")")) {
            while (true) {
                if (pos >= T.size() || T[pos].k != T_ID) fail(pos);
                int pid = T[pos].id;
                for (int x : params) if (x == pid) fail(pos);
                params.push_back(pid);
                pos++;
                if (isOp(",")) { pos++; continue; }
                break;
            }
        }
        expectOp(")");
        expectOp("{");
        int savedLoop = loopDepth;
        bool savedIn = inFunc;
        loopDepth = 0;
        inFunc = true;
        frames.push_back(params);
        FuncDef* f = new FuncDef();
        f->id = id;
        f->line = ln;
        f->params = params;
        f->body = parseStmtsUntilClose();
        frames.pop_back();
        loopDepth = savedLoop;
        inFunc = savedIn;
        funcs[id] = f;
    }

    void parseProgram() {
        frames.push_back({});
        while (pos < T.size()) {
            if (isKw("fn")) parseFuncDef();
            else topStmts.push_back(parseStatement());
        }
    }
};

// ---------------- Runtime ----------------

struct Arr;
struct Value {
    bool isArr = false;
    ll i = 0;
    shared_ptr<Arr> a;
};
struct Arr {
    vector<Value> el;
};

static Value mkInt(ll x) {
    Value v;
    v.i = x;
    return v;
}

struct RtErr {
    int line;
    const char* kind;
};

[[noreturn]] static void rt(int line, const char* kind) {
    throw RtErr{line, kind};
}

static vector<pair<int, Value>> vars;
static size_t base = 0;
static int callDepth = 0;
static Value retVal;
static string outBuf;

static size_t findVar(int id, int line) {
    for (size_t k = vars.size(); k > base; --k) {
        if (vars[k - 1].first == id) return k - 1;
    }
    rt(line, "undefined variable");
}

static Value indexOf(const Value& a, const Value& i, int line) {
    if (!a.isArr || i.isArr) rt(line, "type error");
    if (i.i < 0 || i.i >= (ll)a.a->el.size()) rt(line, "index out of range");
    return a.a->el[i.i];
}

static Value binop(int op, const Value& a, const Value& b, int line) {
    if (op == OP_EQ || op == OP_NE) {
        bool eq = false;
        if (!a.isArr && !b.isArr) eq = (a.i == b.i);
        else if (a.isArr && b.isArr) eq = (a.a == b.a);
        else rt(line, "type error");
        return mkInt((op == OP_EQ) == eq ? 1 : 0);
    }
    if (a.isArr || b.isArr) rt(line, "type error");
    ll x = a.i, y = b.i, r = 0;
    switch (op) {
        case OP_ADD:
            if (__builtin_add_overflow(x, y, &r)) rt(line, "overflow");
            return mkInt(r);
        case OP_SUB:
            if (__builtin_sub_overflow(x, y, &r)) rt(line, "overflow");
            return mkInt(r);
        case OP_MUL:
            if (__builtin_mul_overflow(x, y, &r)) rt(line, "overflow");
            return mkInt(r);
        case OP_DIV:
            if (y == 0) rt(line, "division by zero");
            if (x == LLONG_MIN && y == -1) rt(line, "overflow");
            return mkInt(x / y);
        case OP_MOD:
            if (y == 0) rt(line, "division by zero");
            if (y == -1) return mkInt(0);
            return mkInt(x % y);
        case OP_LT: return mkInt(x < y ? 1 : 0);
        case OP_LE: return mkInt(x <= y ? 1 : 0);
        case OP_GT: return mkInt(x > y ? 1 : 0);
        case OP_GE: return mkInt(x >= y ? 1 : 0);
    }
    return mkInt(0);
}

static St execBlock(const vector<Stmt*>& v);
static St exec(Stmt* s);

static Value eval(Expr* e);

static Value callFunc(Expr* e) {
    auto it = funcs.find(e->id);
    if (it == funcs.end()) rt(e->line, "undefined function");
    FuncDef* f = it->second;
    if (e->kids.size() != f->params.size()) rt(e->line, "wrong argument count");
    vector<Value> args;
    args.reserve(e->kids.size());
    for (Expr* k : e->kids) args.push_back(eval(k));
    if (callDepth >= 1000) rt(e->line, "stack overflow");
    size_t savedBase = base;
    size_t savedSize = vars.size();
    base = savedSize;
    for (size_t k = 0; k < args.size(); k++) vars.push_back({f->params[k], args[k]});
    callDepth++;
    St st = execBlock(f->body);
    Value res = (st == RET) ? retVal : mkInt(0);
    callDepth--;
    vars.resize(savedSize);
    base = savedBase;
    return res;
}

static Value eval(Expr* e) {
    switch (e->kind) {
        case E_LIT:
            return mkInt(e->val);
        case E_VAR:
            return vars[findVar(e->id, e->line)].second;
        case E_INDEX: {
            Value a = eval(e->a);
            Value i = eval(e->b);
            return indexOf(a, i, e->line);
        }
        case E_ARRLIT: {
            Value r;
            r.isArr = true;
            r.a = make_shared<Arr>();
            for (Expr* k : e->kids) {
                Value v = eval(k);
                r.a->el.push_back(v);
            }
            return r;
        }
        case E_ARRNEW: {
            Value n = eval(e->a);
            if (n.isArr) rt(e->line, "type error");
            if (n.i < 0) rt(e->line, "negative size");
            Value r;
            r.isArr = true;
            r.a = make_shared<Arr>();
            r.a->el.resize((size_t)n.i);
            return r;
        }
        case E_LEN: {
            Value v = eval(e->a);
            if (!v.isArr) rt(e->line, "type error");
            return mkInt((ll)v.a->el.size());
        }
        case E_NEG: {
            Value v = eval(e->a);
            if (v.isArr) rt(e->line, "type error");
            if (v.i == LLONG_MIN) rt(e->line, "overflow");
            return mkInt(-v.i);
        }
        case E_NOT: {
            Value v = eval(e->a);
            if (v.isArr) rt(e->line, "type error");
            return mkInt(v.i == 0 ? 1 : 0);
        }
        case E_AND: {
            Value a = eval(e->a);
            if (a.isArr) rt(e->line, "type error");
            if (a.i == 0) return mkInt(0);
            Value b = eval(e->b);
            if (b.isArr) rt(e->line, "type error");
            return mkInt(b.i != 0 ? 1 : 0);
        }
        case E_OR: {
            Value a = eval(e->a);
            if (a.isArr) rt(e->line, "type error");
            if (a.i != 0) return mkInt(1);
            Value b = eval(e->b);
            if (b.isArr) rt(e->line, "type error");
            return mkInt(b.i != 0 ? 1 : 0);
        }
        case E_CALL:
            return callFunc(e);
        case E_BIN: {
            Value a = eval(e->a);
            Value b = eval(e->b);
            return binop(e->op, a, b, e->line);
        }
    }
    return mkInt(0);
}

static void printVal(const Value& v, vector<const Arr*>& stk) {
    if (!v.isArr) {
        outBuf += to_string(v.i);
        return;
    }
    for (const Arr* p : stk) {
        if (p == v.a.get()) {
            outBuf += "[...]";
            return;
        }
    }
    outBuf += '[';
    stk.push_back(v.a.get());
    for (size_t k = 0; k < v.a->el.size(); k++) {
        if (k) outBuf += ", ";
        printVal(v.a->el[k], stk);
    }
    stk.pop_back();
    outBuf += ']';
}

static St execBlock(const vector<Stmt*>& v) {
    size_t mark = vars.size();
    St r = NORM;
    for (Stmt* s : v) {
        r = exec(s);
        if (r != NORM) break;
    }
    vars.resize(mark);
    return r;
}

static St exec(Stmt* s) {
    switch (s->kind) {
        case S_LET: {
            Value v = eval(s->e);
            vars.push_back({s->id, v});
            return NORM;
        }
        case S_ASSIGN: {
            size_t p = findVar(s->id, s->varLine);
            if (s->idx.empty()) {
                Value v = eval(s->e);
                vars[p].second = v;
                return NORM;
            }
            Value cur = vars[p].second;
            size_t k = s->idx.size();
            for (size_t j = 0; j + 1 < k; j++) {
                Value iv = eval(s->idx[j]);
                cur = indexOf(cur, iv, s->idxLines[j]);
            }
            Value iv = eval(s->idx[k - 1]);
            Value v = eval(s->e);
            int ln = s->idxLines[k - 1];
            if (!cur.isArr || iv.isArr) rt(ln, "type error");
            if (iv.i < 0 || iv.i >= (ll)cur.a->el.size()) rt(ln, "index out of range");
            cur.a->el[iv.i] = v;
            return NORM;
        }
        case S_EXPR:
            eval(s->e);
            return NORM;
        case S_PRINT: {
            Value v = eval(s->e);
            vector<const Arr*> stk;
            printVal(v, stk);
            outBuf += '\n';
            return NORM;
        }
        case S_IF: {
            Value c = eval(s->e);
            if (c.isArr) rt(s->line, "type error");
            if (c.i != 0) return execBlock(s->body);
            if (s->elseS) return exec(s->elseS);
            return NORM;
        }
        case S_WHILE: {
            while (true) {
                Value c = eval(s->e);
                if (c.isArr) rt(s->line, "type error");
                if (c.i == 0) break;
                St r = execBlock(s->body);
                if (r == BRK) break;
                if (r == RET) return RET;
            }
            return NORM;
        }
        case S_BREAK:
            return BRK;
        case S_CONT:
            return CONT;
        case S_RET:
            if (s->e) retVal = eval(s->e);
            else retVal = mkInt(0);
            return RET;
        case S_BLOCK:
            return execBlock(s->body);
    }
    return NORM;
}

int main() {
    string src((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    vector<Tok> toks = lexAll(src);
    Parser P(toks);
    try {
        P.parseProgram();
    } catch (SynErr& e) {
        printf("SYNTAX ERROR line %d\n", e.line);
        return 0;
    }
    try {
        for (Stmt* s : topStmts) exec(s);
    } catch (RtErr& e) {
        outBuf += "RUNTIME ERROR line " + to_string(e.line) + ": " + e.kind + "\n";
    }
    fwrite(outBuf.data(), 1, outBuf.size(), stdout);
    return 0;
}
```