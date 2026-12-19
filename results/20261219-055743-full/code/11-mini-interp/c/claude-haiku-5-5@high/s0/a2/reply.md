```c
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum {
    TK_EOF, TK_INT, TK_ID, TK_INVALID,
    KW_FN, KW_LET, KW_IF, KW_ELSE, KW_WHILE, KW_BREAK, KW_CONTINUE,
    KW_RETURN, KW_PRINT, KW_ARRAY, KW_LEN,
    OP_PLUS, OP_MINUS, OP_STAR, OP_SLASH, OP_PERCENT,
    OP_EQ, OP_NE, OP_LT, OP_LE, OP_GT, OP_GE,
    OP_AND, OP_OR, OP_NOT, OP_ASSIGN,
    OP_LP, OP_RP, OP_LB, OP_RB, OP_LC, OP_RC, OP_COMMA, OP_SEMI
};

typedef struct { int kind; int line; long long val; char *text; } Token;

static Token *toks = NULL;
static int ntok = 0, tcap = 0;
static int p = 0;

static void *grow(void *arr, int *cap, int n, size_t esz) {
    if (n >= *cap) {
        *cap = *cap ? *cap * 2 : 4;
        arr = realloc(arr, (size_t)(*cap) * esz);
        if (!arr) exit(1);
    }
    return arr;
}

static void addtok(int kind, int line, long long val, char *text) {
    if (ntok >= tcap) {
        tcap = tcap ? tcap * 2 : 1024;
        toks = realloc(toks, sizeof(Token) * (size_t)tcap);
        if (!toks) exit(1);
    }
    toks[ntok].kind = kind;
    toks[ntok].line = line;
    toks[ntok].val = val;
    toks[ntok].text = text;
    ntok++;
}

static int is_digit(char c) { return c >= '0' && c <= '9'; }
static int is_alpha(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static const struct { const char *s; int k; } keywords[] = {
    {"fn", KW_FN}, {"let", KW_LET}, {"if", KW_IF}, {"else", KW_ELSE},
    {"while", KW_WHILE}, {"break", KW_BREAK}, {"continue", KW_CONTINUE},
    {"return", KW_RETURN}, {"print", KW_PRINT}, {"array", KW_ARRAY}, {"len", KW_LEN},
};

static void lex(const char *src, size_t len) {
    size_t pos = 0;
    int line = 1;
    while (pos < len) {
        char c = src[pos];
        if (c == '\n') { line++; pos++; continue; }
        if (c == ' ' || c == '\t' || c == '\r' || c == '\f' || c == '\v') { pos++; continue; }
        if (c == '#') {
            while (pos < len && src[pos] != '\n') pos++;
            continue;
        }
        if (is_digit(c)) {
            long long v = 0;
            int bad = 0;
            while (pos < len && is_digit(src[pos])) {
                int d = src[pos] - '0';
                if (!bad) {
                    if (v > (LLONG_MAX - d) / 10) bad = 1;
                    else v = v * 10 + d;
                }
                pos++;
            }
            addtok(bad ? TK_INVALID : TK_INT, line, v, NULL);
            continue;
        }
        if (is_alpha(c)) {
            size_t st = pos;
            while (pos < len && (is_alpha(src[pos]) || is_digit(src[pos]))) pos++;
            size_t n = pos - st;
            int kw = -1;
            for (size_t k = 0; k < sizeof(keywords) / sizeof(keywords[0]); k++) {
                if (strlen(keywords[k].s) == n && memcmp(keywords[k].s, src + st, n) == 0) {
                    kw = keywords[k].k;
                    break;
                }
            }
            if (kw >= 0) {
                addtok(kw, line, 0, NULL);
            } else {
                char *t = malloc(n + 1);
                memcpy(t, src + st, n);
                t[n] = 0;
                addtok(TK_ID, line, 0, t);
            }
            continue;
        }
        int two = -1;
        if (pos + 1 < len) {
            char d = src[pos + 1];
            if (c == '=' && d == '=') two = OP_EQ;
            else if (c == '!' && d == '=') two = OP_NE;
            else if (c == '<' && d == '=') two = OP_LE;
            else if (c == '>' && d == '=') two = OP_GE;
            else if (c == '&' && d == '&') two = OP_AND;
            else if (c == '|' && d == '|') two = OP_OR;
        }
        if (two >= 0) {
            addtok(two, line, 0, NULL);
            pos += 2;
            continue;
        }
        int one = -1;
        switch (c) {
            case '+': one = OP_PLUS; break;
            case '-': one = OP_MINUS; break;
            case '*': one = OP_STAR; break;
            case '/': one = OP_SLASH; break;
            case '%': one = OP_PERCENT; break;
            case '<': one = OP_LT; break;
            case '>': one = OP_GT; break;
            case '!': one = OP_NOT; break;
            case '=': one = OP_ASSIGN; break;
            case '(': one = OP_LP; break;
            case ')': one = OP_RP; break;
            case '[': one = OP_LB; break;
            case ']': one = OP_RB; break;
            case '{': one = OP_LC; break;
            case '}': one = OP_RC; break;
            case ',': one = OP_COMMA; break;
            case ';': one = OP_SEMI; break;
            default: break;
        }
        if (one >= 0) addtok(one, line, 0, NULL);
        else addtok(TK_INVALID, line, 0, NULL);
        pos++;
    }
    int eofline = ntok ? toks[ntok - 1].line : 1;
    addtok(TK_EOF, eofline, 0, NULL);
}

/* ---------- AST ---------- */

typedef struct Expr Expr;
typedef struct Stmt Stmt;
typedef struct { Stmt **items; int n; } Block;

enum { E_INT, E_VAR, E_INDEX, E_CALL, E_ARRLIT, E_ARRNEW, E_LEN, E_UNOP, E_BINOP, E_AND, E_OR };

struct Expr {
    int kind, op, line, paren, nargs;
    long long ival;
    char *name;
    Expr *a, *b;
    Expr **args;
};

enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };

struct Stmt {
    int kind, line, line2, nidx;
    char *name;
    Expr *e;
    Expr **idx;
    int *idxline;
    Block blk;
    Stmt *els;
};

typedef struct {
    char *name;
    int line;
    char **params;
    int nparams;
    Block body;
} FuncDef;

static FuncDef **flist = NULL;
static int nflist = 0, fcap = 0;
static Block topb;
static int topcap = 0;
static int in_func = 0, loop_depth = 0;

typedef struct { char *name; int depth; } Decl;
static Decl *decls = NULL;
static int ndecl = 0, dcap = 0, cur_depth = 0;

static void syn_err(const Token *t) {
    printf("SYNTAX ERROR line %d\n", t->line);
    exit(0);
}

static void expect(int kind) {
    if (toks[p].kind != kind) syn_err(&toks[p]);
    p++;
}

static void scope_enter(void) { cur_depth++; }

static void scope_exit(void) {
    while (ndecl > 0 && decls[ndecl - 1].depth == cur_depth) ndecl--;
    cur_depth--;
}

static void declare(const Token *t) {
    for (int i = ndecl - 1; i >= 0; i--) {
        if (decls[i].depth < cur_depth) break;
        if (strcmp(decls[i].name, t->text) == 0) syn_err(t);
    }
    decls = grow(decls, &dcap, ndecl, sizeof(Decl));
    decls[ndecl].name = t->text;
    decls[ndecl].depth = cur_depth;
    ndecl++;
}

static Expr *newexpr(int kind, int line) {
    Expr *e = calloc(1, sizeof(Expr));
    e->kind = kind;
    e->line = line;
    return e;
}

static Stmt *newstmt(int kind, int line) {
    Stmt *s = calloc(1, sizeof(Stmt));
    s->kind = kind;
    s->line = line;
    return s;
}

static Expr *mkbin(int kind, int op, int line, Expr *a, Expr *b) {
    Expr *e = newexpr(kind, line);
    e->op = op;
    e->a = a;
    e->b = b;
    return e;
}

static Expr *parse_expr(void);

static void parse_args(Expr *e, int close) {
    int cap = 0;
    e->args = NULL;
    e->nargs = 0;
    if (toks[p].kind == close) { p++; return; }
    for (;;) {
        Expr *x = parse_expr();
        e->args = grow(e->args, &cap, e->nargs, sizeof(Expr *));
        e->args[e->nargs++] = x;
        if (toks[p].kind == OP_COMMA) { p++; continue; }
        break;
    }
    expect(close);
}

static Expr *parse_primary(void) {
    Token *t = &toks[p];
    Expr *e;
    switch (t->kind) {
        case TK_INT:
            p++;
            e = newexpr(E_INT, t->line);
            e->ival = t->val;
            return e;
        case TK_ID:
            p++;
            if (toks[p].kind == OP_LP) {
                p++;
                e = newexpr(E_CALL, t->line);
                e->name = t->text;
                parse_args(e, OP_RP);
                return e;
            }
            e = newexpr(E_VAR, t->line);
            e->name = t->text;
            return e;
        case KW_ARRAY:
        case KW_LEN: {
            int kind = (t->kind == KW_ARRAY) ? E_ARRNEW : E_LEN;
            int line = t->line;
            p++;
            expect(OP_LP);
            Expr *a = parse_expr();
            expect(OP_RP);
            e = newexpr(kind, line);
            e->a = a;
            return e;
        }
        case OP_LP:
            p++;
            e = parse_expr();
            expect(OP_RP);
            e->paren = 1;
            return e;
        case OP_LB: {
            int line = t->line;
            p++;
            e = newexpr(E_ARRLIT, line);
            parse_args(e, OP_RB);
            return e;
        }
        default:
            syn_err(t);
    }
    return NULL;
}

static Expr *parse_postfix(void) {
    Expr *e = parse_primary();
    while (toks[p].kind == OP_LB) {
        int line = toks[p].line;
        p++;
        Expr *i = parse_expr();
        expect(OP_RB);
        Expr *n = newexpr(E_INDEX, line);
        n->a = e;
        n->b = i;
        e = n;
    }
    return e;
}

static Expr *parse_unary(void) {
    int k = toks[p].kind;
    if (k == OP_MINUS || k == OP_NOT) {
        int line = toks[p].line;
        p++;
        Expr *a = parse_unary();
        Expr *e = newexpr(E_UNOP, line);
        e->op = k;
        e->a = a;
        return e;
    }
    return parse_postfix();
}

static Expr *parse_product(void) {
    Expr *l = parse_unary();
    for (;;) {
        int k = toks[p].kind;
        if (k != OP_STAR && k != OP_SLASH && k != OP_PERCENT) break;
        int line = toks[p].line;
        p++;
        Expr *r = parse_unary();
        l = mkbin(E_BINOP, k, line, l, r);
    }
    return l;
}

static Expr *parse_sum(void) {
    Expr *l = parse_product();
    for (;;) {
        int k = toks[p].kind;
        if (k != OP_PLUS && k != OP_MINUS) break;
        int line = toks[p].line;
        p++;
        Expr *r = parse_product();
        l = mkbin(E_BINOP, k, line, l, r);
    }
    return l;
}

static Expr *parse_relation(void) {
    Expr *l = parse_sum();
    int k = toks[p].kind;
    if (k == OP_LT || k == OP_LE || k == OP_GT || k == OP_GE) {
        int line = toks[p].line;
        p++;
        Expr *r = parse_sum();
        l = mkbin(E_BINOP, k, line, l, r);
    }
    return l;
}

static Expr *parse_equality(void) {
    Expr *l = parse_relation();
    int k = toks[p].kind;
    if (k == OP_EQ || k == OP_NE) {
        int line = toks[p].line;
        p++;
        Expr *r = parse_relation();
        l = mkbin(E_BINOP, k, line, l, r);
    }
    return l;
}

static Expr *parse_and(void) {
    Expr *l = parse_equality();
    while (toks[p].kind == OP_AND) {
        int line = toks[p].line;
        p++;
        Expr *r = parse_equality();
        l = mkbin(E_AND, OP_AND, line, l, r);
    }
    return l;
}

static Expr *parse_or(void) {
    Expr *l = parse_and();
    while (toks[p].kind == OP_OR) {
        int line = toks[p].line;
        p++;
        Expr *r = parse_and();
        l = mkbin(E_OR, OP_OR, line, l, r);
    }
    return l;
}

static Expr *parse_expr(void) { return parse_or(); }

static int is_target(Expr *e) {
    if (e->paren) return 0;
    while (e->kind == E_INDEX) {
        e = e->a;
        if (e->paren) return 0;
    }
    return e->kind == E_VAR;
}

static Block parse_block_inner(void);
static Block parse_block(void);
static Stmt *parse_stmt(void);

static Stmt *parse_if(void) {
    int line = toks[p].line;
    p++;
    expect(OP_LP);
    Expr *c = parse_expr();
    expect(OP_RP);
    Block b = parse_block();
    Stmt *s = newstmt(S_IF, line);
    s->e = c;
    s->blk = b;
    if (toks[p].kind == KW_ELSE) {
        p++;
        if (toks[p].kind == KW_IF) {
            s->els = parse_if();
        } else if (toks[p].kind == OP_LC) {
            Stmt *eb = newstmt(S_BLOCK, toks[p].line);
            eb->blk = parse_block();
            s->els = eb;
        } else {
            syn_err(&toks[p]);
        }
    }
    return s;
}

static Stmt *parse_stmt(void) {
    Token *t = &toks[p];
    switch (t->kind) {
        case KW_LET: {
            p++;
            Token *id = &toks[p];
            if (id->kind != TK_ID) syn_err(id);
            declare(id);
            p++;
            expect(OP_ASSIGN);
            Expr *e = parse_expr();
            expect(OP_SEMI);
            Stmt *s = newstmt(S_LET, id->line);
            s->name = id->text;
            s->e = e;
            return s;
        }
        case KW_PRINT: {
            p++;
            Expr *e = parse_expr();
            expect(OP_SEMI);
            Stmt *s = newstmt(S_PRINT, t->line);
            s->e = e;
            return s;
        }
        case KW_IF:
            return parse_if();
        case KW_WHILE: {
            int line = t->line;
            p++;
            expect(OP_LP);
            Expr *c = parse_expr();
            expect(OP_RP);
            loop_depth++;
            Block b = parse_block();
            loop_depth--;
            Stmt *s = newstmt(S_WHILE, line);
            s->e = c;
            s->blk = b;
            return s;
        }
        case KW_BREAK:
        case KW_CONTINUE: {
            if (loop_depth == 0) syn_err(t);
            int kind = (t->kind == KW_BREAK) ? S_BREAK : S_CONTINUE;
            int line = t->line;
            p++;
            expect(OP_SEMI);
            return newstmt(kind, line);
        }
        case KW_RETURN: {
            if (!in_func) syn_err(t);
            int line = t->line;
            p++;
            Expr *e = NULL;
            if (toks[p].kind != OP_SEMI) e = parse_expr();
            expect(OP_SEMI);
            Stmt *s = newstmt(S_RETURN, line);
            s->e = e;
            return s;
        }
        case OP_LC: {
            Stmt *s = newstmt(S_BLOCK, t->line);
            s->blk = parse_block();
            return s;
        }
        default: {
            Expr *e = parse_expr();
            if (toks[p].kind == OP_ASSIGN) {
                Token *eq = &toks[p];
                if (!is_target(e)) syn_err(eq);
                p++;
                int n = 0;
                Expr *c = e;
                while (c->kind == E_INDEX) { n++; c = c->a; }
                Stmt *s = newstmt(S_ASSIGN, c->line);
                s->name = c->name;
                s->line2 = e->line;
                s->nidx = n;
                if (n > 0) {
                    s->idx = malloc(sizeof(Expr *) * (size_t)n);
                    s->idxline = malloc(sizeof(int) * (size_t)n);
                }
                c = e;
                int k = n - 1;
                while (c->kind == E_INDEX) {
                    s->idx[k] = c->b;
                    s->idxline[k] = c->line;
                    k--;
                    c = c->a;
                }
                s->e = parse_expr();
                expect(OP_SEMI);
                return s;
            }
            expect(OP_SEMI);
            Stmt *s = newstmt(S_EXPR, t->line);
            s->e = e;
            return s;
        }
    }
    return NULL;
}

static Block parse_block_inner(void) {
    Block b;
    b.items = NULL;
    b.n = 0;
    int cap = 0;
    expect(OP_LC);
    while (toks[p].kind != OP_RC) {
        Stmt *s = parse_stmt();
        b.items = grow(b.items, &cap, b.n, sizeof(Stmt *));
        b.items[b.n++] = s;
    }
    p++;
    return b;
}

static Block parse_block(void) {
    scope_enter();
    Block b = parse_block_inner();
    scope_exit();
    return b;
}

static void parse_funcdef(void) {
    p++; /* fn */
    const Token *id = &toks[p];
    if (id->kind != TK_ID) syn_err(id);
    for (int i = 0; i < nflist; i++)
        if (strcmp(flist[i]->name, id->text) == 0) syn_err(id);
    p++;
    expect(OP_LP);
    scope_enter();
    FuncDef *f = calloc(1, sizeof(FuncDef));
    f->name = id->text;
    f->line = id->line;
    int cap = 0;
    if (toks[p].kind != OP_RP) {
        for (;;) {
            const Token *pt = &toks[p];
            if (pt->kind != TK_ID) syn_err(pt);
            declare(pt);
            f->params = grow(f->params, &cap, f->nparams, sizeof(char *));
            f->params[f->nparams++] = pt->text;
            p++;
            if (toks[p].kind == OP_COMMA) { p++; continue; }
            break;
        }
    }
    expect(OP_RP);
    int saved_in = in_func, saved_loop = loop_depth;
    in_func = 1;
    loop_depth = 0;
    f->body = parse_block_inner();
    in_func = saved_in;
    loop_depth = saved_loop;
    scope_exit();
    flist = grow(flist, &fcap, nflist, sizeof(FuncDef *));
    flist[nflist++] = f;
}

static void parse_program(void) {
    p = 0;
    while (toks[p].kind != TK_EOF) {
        if (toks[p].kind == KW_FN) {
            parse_funcdef();
        } else {
            Stmt *s = parse_stmt();
            topb.items = grow(topb.items, &topcap, topb.n, sizeof(Stmt *));
            topb.items[topb.n++] = s;
        }
    }
}

/* ---------- Interpreter ---------- */

typedef struct Arr Arr;
typedef struct { int isarr; long long i; Arr *a; } Val;
struct Arr { long long n; Val *e; };

typedef struct { const char *name; Val v; } Var;
static Var *vars = NULL;
static int nvars = 0, vcap = 0, frame_base = 0, call_depth = 0;
static Val retval;

enum { ST_NORMAL, ST_BREAK, ST_CONTINUE, ST_RETURN };

static void rt_error(int line, const char *kind) {
    printf("RUNTIME ERROR line %d: %s\n", line, kind);
    exit(0);
}

static Val mkint(long long x) {
    Val v;
    v.isarr = 0;
    v.i = x;
    v.a = NULL;
    return v;
}

static Val mkarr(Arr *a) {
    Val v;
    v.isarr = 1;
    v.i = 0;
    v.a = a;
    return v;
}

static Arr *newarr(long long n) {
    Arr *a = malloc(sizeof(Arr));
    a->n = n;
    a->e = (n > 0) ? calloc((size_t)n, sizeof(Val)) : NULL;
    return a;
}

static void push_var(const char *name, Val v) {
    vars = grow(vars, &vcap, nvars, sizeof(Var));
    vars[nvars].name = name;
    vars[nvars].v = v;
    nvars++;
}

static int lookup(const char *name, int line) {
    for (int i = nvars - 1; i >= frame_base; i--)
        if (strcmp(vars[i].name, name) == 0) return i;
    rt_error(line, "undefined variable");
    return -1;
}

static FuncDef *find_func(const char *name) {
    for (int i = 0; i < nflist; i++)
        if (strcmp(flist[i]->name, name) == 0) return flist[i];
    return NULL;
}

static Val index_get(Val b, Val iv, int line) {
    if (!b.isarr || iv.isarr) rt_error(line, "type error");
    if (iv.i < 0 || iv.i >= b.a->n) rt_error(line, "index out of range");
    return b.a->e[iv.i];
}

static Val binop(int op, Val l, Val r, int line) {
    if (op == OP_EQ || op == OP_NE) {
        int eq;
        if (l.isarr != r.isarr) rt_error(line, "type error");
        if (l.isarr) eq = (l.a == r.a);
        else eq = (l.i == r.i);
        return mkint((op == OP_EQ) ? eq : !eq);
    }
    if (l.isarr || r.isarr) rt_error(line, "type error");
    long long a = l.i, b = r.i, res;
    switch (op) {
        case OP_PLUS:
            if (__builtin_add_overflow(a, b, &res)) rt_error(line, "overflow");
            return mkint(res);
        case OP_MINUS:
            if (__builtin_sub_overflow(a, b, &res)) rt_error(line, "overflow");
            return mkint(res);
        case OP_STAR:
            if (__builtin_mul_overflow(a, b, &res)) rt_error(line, "overflow");
            return mkint(res);
        case OP_SLASH:
        case OP_PERCENT:
            if (b == 0) rt_error(line, "division by zero");
            if (b == -1 && a == LLONG_MIN) {
                if (op == OP_SLASH) rt_error(line, "overflow");
                return mkint(0);
            }
            return mkint(op == OP_SLASH ? a / b : a % b);
        case OP_LT: return mkint(a < b);
        case OP_LE: return mkint(a <= b);
        case OP_GT: return mkint(a > b);
        case OP_GE: return mkint(a >= b);
        default: break;
    }
    return mkint(0);
}

static Val eval(Expr *e);
static int exec_block(Block *b);

static Val call(Expr *e) {
    FuncDef *f = find_func(e->name);
    if (!f) rt_error(e->line, "undefined function");
    if (e->nargs != f->nparams) rt_error(e->line, "wrong argument count");
    int n = e->nargs;
    Val *av = malloc(sizeof(Val) * (size_t)(n + 1));
    for (int i = 0; i < n; i++) av[i] = eval(e->args[i]);
    if (call_depth >= 1000) rt_error(e->line, "stack overflow");
    int saved_base = frame_base, saved_n = nvars;
    frame_base = nvars;
    for (int i = 0; i < n; i++) push_var(f->params[i], av[i]);
    free(av);
    call_depth++;
    int st = exec_block(&f->body);
    call_depth--;
    nvars = saved_n;
    frame_base = saved_base;
    if (st == ST_RETURN) return retval;
    return mkint(0);
}

static Val eval(Expr *e) {
    switch (e->kind) {
        case E_INT:
            return mkint(e->ival);
        case E_VAR: {
            int idx = lookup(e->name, e->line);
            return vars[idx].v;
        }
        case E_INDEX: {
            Val b = eval(e->a);
            Val iv = eval(e->b);
            return index_get(b, iv, e->line);
        }
        case E_CALL:
            return call(e);
        case E_ARRLIT: {
            Arr *a = newarr(e->nargs);
            for (int i = 0; i < e->nargs; i++) a->e[i] = eval(e->args[i]);
            return mkarr(a);
        }
        case E_ARRNEW: {
            Val v = eval(e->a);
            if (v.isarr) rt_error(e->line, "type error");
            if (v.i < 0) rt_error(e->line, "negative size");
            return mkarr(newarr(v.i));
        }
        case E_LEN: {
            Val v = eval(e->a);
            if (!v.isarr) rt_error(e->line, "type error");
            return mkint(v.a->n);
        }
        case E_UNOP: {
            Val v = eval(e->a);
            if (v.isarr) rt_error(e->line, "type error");
            if (e->op == OP_MINUS) {
                if (v.i == LLONG_MIN) rt_error(e->line, "overflow");
                return mkint(-v.i);
            }
            return mkint(v.i == 0);
        }
        case E_BINOP: {
            Val l = eval(e->a);
            Val r = eval(e->b);
            return binop(e->op, l, r, e->line);
        }
        case E_AND: {
            Val l = eval(e->a);
            if (l.isarr) rt_error(e->line, "type error");
            if (l.i == 0) return mkint(0);
            Val r = eval(e->b);
            if (r.isarr) rt_error(e->line, "type error");
            return mkint(r.i != 0);
        }
        case E_OR: {
            Val l = eval(e->a);
            if (l.isarr) rt_error(e->line, "type error");
            if (l.i != 0) return mkint(1);
            Val r = eval(e->b);
            if (r.isarr) rt_error(e->line, "type error");
            return mkint(r.i != 0);
        }
    }
    return mkint(0);
}

static Arr **pst = NULL;
static int psp = 0, pcap = 0;

static int on_stack(Arr *a) {
    for (int i = 0; i < psp; i++)
        if (pst[i] == a) return 1;
    return 0;
}

static void print_arr(Arr *a) {
    pst = grow(pst, &pcap, psp, sizeof(Arr *));
    pst[psp++] = a;
    putchar('[');
    for (long long i = 0; i < a->n; i++) {
        if (i) fputs(", ", stdout);
        Val v = a->e[i];
        if (!v.isarr) printf("%lld", v.i);
        else if (on_stack(v.a)) fputs("[...]", stdout);
        else print_arr(v.a);
    }
    putchar(']');
    psp--;
}

static void print_val(Val v) {
    if (!v.isarr) printf("%lld", v.i);
    else print_arr(v.a);
}

static int exec_stmt(Stmt *s);

static int exec_block(Block *b) {
    int mark = nvars;
    for (int i = 0; i < b->n; i++) {
        int st = exec_stmt(b->items[i]);
        if (st) {
            nvars = mark;
            return st;
        }
    }
    nvars = mark;
    return ST_NORMAL;
}

static int exec_stmt(Stmt *s) {
    switch (s->kind) {
        case S_LET: {
            Val v = eval(s->e);
            push_var(s->name, v);
            return ST_NORMAL;
        }
        case S_ASSIGN: {
            int idx = lookup(s->name, s->line);
            if (s->nidx == 0) {
                Val v = eval(s->e);
                vars[idx].v = v;
                return ST_NORMAL;
            }
            Val cur = vars[idx].v;
            for (int j = 0; j < s->nidx - 1; j++) {
                Val iv = eval(s->idx[j]);
                cur = index_get(cur, iv, s->idxline[j]);
            }
            Val ik = eval(s->idx[s->nidx - 1]);
            Val v = eval(s->e);
            if (!cur.isarr) rt_error(s->line2, "type error");
            if (ik.isarr) rt_error(s->line2, "type error");
            if (ik.i < 0 || ik.i >= cur.a->n) rt_error(s->line2, "index out of range");
            cur.a->e[ik.i] = v;
            return ST_NORMAL;
        }
        case S_EXPR:
            eval(s->e);
            return ST_NORMAL;
        case S_PRINT: {
            Val v = eval(s->e);
            print_val(v);
            putchar('\n');
            return ST_NORMAL;
        }
        case S_IF: {
            Val c = eval(s->e);
            if (c.isarr) rt_error(s->line, "type error");
            if (c.i != 0) return exec_block(&s->blk);
            if (s->els) return exec_stmt(s->els);
            return ST_NORMAL;
        }
        case S_WHILE: {
            for (;;) {
                Val c = eval(s->e);
                if (c.isarr) rt_error(s->line, "type error");
                if (c.i == 0) break;
                int st = exec_block(&s->blk);
                if (st == ST_BREAK) break;
                if (st == ST_RETURN) return ST_RETURN;
            }
            return ST_NORMAL;
        }
        case S_BREAK:
            return ST_BREAK;
        case S_CONTINUE:
            return ST_CONTINUE;
        case S_RETURN: {
            Val v;
            if (s->e) v = eval(s->e);
            else v = mkint(0);
            retval = v;
            return ST_RETURN;
        }
        case S_BLOCK:
            return exec_block(&s->blk);
    }
    return ST_NORMAL;
}

static void run_program(void) {
    frame_base = 0;
    nvars = 0;
    call_depth = 0;
    for (int i = 0; i < topb.n; i++) exec_stmt(topb.items[i]);
}

static char *readall(size_t *len) {
    size_t cap = 65536, n = 0;
    char *buf = malloc(cap);
    size_t r;
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            buf = realloc(buf, cap);
            if (!buf) exit(1);
        }
    }
    *len = n;
    return buf;
}

int main(void) {
    size_t len;
    char *src = readall(&len);
    lex(src, len);
    parse_program();
    run_program();
    return 0;
}
```