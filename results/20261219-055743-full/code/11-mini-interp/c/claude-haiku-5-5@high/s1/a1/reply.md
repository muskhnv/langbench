```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

enum {
    T_INT, T_IDENT, T_FN, T_LET, T_IF, T_ELSE, T_WHILE, T_BREAK, T_CONTINUE,
    T_RETURN, T_PRINT, T_ARRAY, T_LEN,
    T_PLUS, T_MINUS, T_STAR, T_SLASH, T_PERCENT, T_EQEQ, T_NEQ,
    T_LT, T_LE, T_GT, T_GE, T_ANDAND, T_OROR, T_NOT, T_ASSIGN,
    T_LPAREN, T_RPAREN, T_LBRACK, T_RBRACK, T_LBRACE, T_RBRACE,
    T_COMMA, T_SEMI, T_INVALID, T_EOF
};

typedef struct { int type; int line; int64_t ival; int sym; } Tok;

static Tok *toks = NULL;
static int ntok = 0, tcap = 0;
static int P = 0;
static Tok eoftok;

static int nsym = 0;
#define HSZ 65536
static int htab[HSZ];
static char *symname[HSZ / 2];

static int intern(const char *s, int len) {
    unsigned h = 2166136261u;
    for (int i = 0; i < len; i++) { h ^= (unsigned char)s[i]; h *= 16777619u; }
    h &= HSZ - 1;
    for (;;) {
        int id = htab[h];
        if (id < 0) break;
        if ((int)strlen(symname[id]) == len && memcmp(symname[id], s, len) == 0) return id;
        h = (h + 1) & (HSZ - 1);
    }
    char *cp = malloc(len + 1);
    memcpy(cp, s, len);
    cp[len] = 0;
    symname[nsym] = cp;
    htab[h] = nsym;
    return nsym++;
}

static int is_alpha_(int c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
static int is_digit_(int c) { return c >= '0' && c <= '9'; }

static void add_tok(Tok t) {
    if (ntok == tcap) {
        tcap = tcap ? tcap * 2 : 1024;
        toks = realloc(toks, sizeof(Tok) * tcap);
    }
    toks[ntok++] = t;
}

static int keyword_type(const char *s, int len) {
    static const char *kw[] = {"fn", "let", "if", "else", "while", "break", "continue",
                               "return", "print", "array", "len"};
    static const int kt[] = {T_FN, T_LET, T_IF, T_ELSE, T_WHILE, T_BREAK, T_CONTINUE,
                             T_RETURN, T_PRINT, T_ARRAY, T_LEN};
    for (int i = 0; i < 11; i++)
        if ((int)strlen(kw[i]) == len && memcmp(kw[i], s, len) == 0) return kt[i];
    return -1;
}

static void lex(const char *src, size_t n) {
    size_t i = 0;
    int line = 1;
    while (i < n) {
        char c = src[i];
        if (c == '\n') { line++; i++; continue; }
        if (c == ' ' || c == '\t' || c == '\r' || c == '\f' || c == '\v') { i++; continue; }
        if (c == '#') { while (i < n && src[i] != '\n') i++; continue; }
        Tok t;
        memset(&t, 0, sizeof t);
        t.line = line;
        t.sym = -1;
        if (is_digit_(c)) {
            size_t j = i;
            int64_t v = 0;
            int bad = 0;
            while (j < n && is_digit_(src[j])) {
                int d = src[j] - '0';
                if (!bad) {
                    if (v > (INT64_MAX - d) / 10) bad = 1;
                    else v = v * 10 + d;
                }
                j++;
            }
            t.type = bad ? T_INVALID : T_INT;
            t.ival = v;
            i = j;
        } else if (is_alpha_(c)) {
            size_t j = i;
            while (j < n && (is_alpha_(src[j]) || is_digit_(src[j]))) j++;
            int kt = keyword_type(src + i, (int)(j - i));
            if (kt >= 0) t.type = kt;
            else { t.type = T_IDENT; t.sym = intern(src + i, (int)(j - i)); }
            i = j;
        } else {
            int c2 = (i + 1 < n) ? src[i + 1] : 0;
            int len = 1;
            switch (c) {
                case '+': t.type = T_PLUS; break;
                case '-': t.type = T_MINUS; break;
                case '*': t.type = T_STAR; break;
                case '/': t.type = T_SLASH; break;
                case '%': t.type = T_PERCENT; break;
                case '(': t.type = T_LPAREN; break;
                case ')': t.type = T_RPAREN; break;
                case '[': t.type = T_LBRACK; break;
                case ']': t.type = T_RBRACK; break;
                case '{': t.type = T_LBRACE; break;
                case '}': t.type = T_RBRACE; break;
                case ',': t.type = T_COMMA; break;
                case ';': t.type = T_SEMI; break;
                case '=':
                    if (c2 == '=') { t.type = T_EQEQ; len = 2; } else t.type = T_ASSIGN;
                    break;
                case '!':
                    if (c2 == '=') { t.type = T_NEQ; len = 2; } else t.type = T_NOT;
                    break;
                case '<':
                    if (c2 == '=') { t.type = T_LE; len = 2; } else t.type = T_LT;
                    break;
                case '>':
                    if (c2 == '=') { t.type = T_GE; len = 2; } else t.type = T_GT;
                    break;
                case '&':
                    if (c2 == '&') { t.type = T_ANDAND; len = 2; } else t.type = T_INVALID;
                    break;
                case '|':
                    if (c2 == '|') { t.type = T_OROR; len = 2; } else t.type = T_INVALID;
                    break;
                default:
                    t.type = T_INVALID;
                    break;
            }
            i += len;
        }
        add_tok(t);
    }
}

/* ---------- AST ---------- */

typedef struct Expr Expr;
typedef struct Stmt Stmt;

enum { E_INT, E_VAR, E_INDEX, E_CALL, E_ARRAY, E_NEW, E_LEN, E_UNARY, E_BIN };
struct Expr {
    int kind, op, line, paren, sym, nargs;
    int64_t ival;
    Expr *a, *b;
    Expr **args;
};

enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };
struct Stmt {
    int kind, line, sym;
    Expr *e;
    Expr **idx;
    int *idxline;
    int nidx;
    Stmt *s1, *s2;
    Stmt **body;
    int nbody;
};

typedef struct { void **v; int n, cap; } PList;
static void pl_add(PList *l, void *p) {
    if (l->n == l->cap) {
        l->cap = l->cap ? l->cap * 2 : 8;
        l->v = realloc(l->v, sizeof(void *) * l->cap);
    }
    l->v[l->n++] = p;
}

static Expr *new_expr(int kind, int line) {
    Expr *e = calloc(1, sizeof *e);
    e->kind = kind;
    e->line = line;
    return e;
}
static Stmt *new_stmt(int kind, int line) {
    Stmt *s = calloc(1, sizeof *s);
    s->kind = kind;
    s->line = line;
    return s;
}
static Expr *mk_bin(int op, Expr *l, Expr *r, int line) {
    Expr *e = new_expr(E_BIN, line);
    e->op = op;
    e->a = l;
    e->b = r;
    return e;
}

typedef struct { int nparams; int *params; Stmt *body; } Func;
static Func *funcs = NULL;
static int nfuncs = 0, fcap = 0;
static int *fn_of = NULL;

/* ---------- parser ---------- */

static void syn_error(int line) {
    printf("SYNTAX ERROR line %d\n", line);
    exit(0);
}

static Tok *cur(void) {
    if (P < ntok) return &toks[P];
    eoftok.type = T_EOF;
    eoftok.line = ntok > 0 ? toks[ntok - 1].line : 1;
    return &eoftok;
}
static void adv(void) { if (P < ntok) P++; }
static void expect(int type) {
    Tok *t = cur();
    if (t->type != type) syn_error(t->line);
    adv();
}

static int *decl = NULL;
static int ndecl = 0, cur_blk = 0;
static int loop_depth = 0, in_func = 0;

static int push_block(void) { int saved = cur_blk; cur_blk = ndecl; return saved; }
static void pop_block(int saved) { ndecl = cur_blk; cur_blk = saved; }
static void check_dup(int sym, int line) {
    for (int i = cur_blk; i < ndecl; i++)
        if (decl[i] == sym) syn_error(line);
}
static void add_decl(int sym) { decl[ndecl++] = sym; }

static Expr *parse_expr(void);

static Expr *parse_primary(void) {
    Tok *t = cur();
    switch (t->type) {
        case T_INT: {
            Expr *e = new_expr(E_INT, t->line);
            e->ival = t->ival;
            adv();
            return e;
        }
        case T_IDENT: {
            int sym = t->sym, line = t->line;
            adv();
            if (cur()->type == T_LPAREN) {
                adv();
                PList l = {0};
                if (cur()->type != T_RPAREN) {
                    for (;;) {
                        pl_add(&l, parse_expr());
                        if (cur()->type == T_COMMA) { adv(); continue; }
                        break;
                    }
                }
                expect(T_RPAREN);
                Expr *e = new_expr(E_CALL, line);
                e->sym = sym;
                e->nargs = l.n;
                e->args = (Expr **)l.v;
                return e;
            }
            Expr *e = new_expr(E_VAR, line);
            e->sym = sym;
            return e;
        }
        case T_ARRAY:
        case T_LEN: {
            int line = t->line;
            int kind = (t->type == T_ARRAY) ? E_NEW : E_LEN;
            adv();
            expect(T_LPAREN);
            Expr *a = parse_expr();
            expect(T_RPAREN);
            Expr *e = new_expr(kind, line);
            e->a = a;
            return e;
        }
        case T_LPAREN: {
            adv();
            Expr *e = parse_expr();
            expect(T_RPAREN);
            e->paren = 1;
            return e;
        }
        case T_LBRACK: {
            int line = t->line;
            adv();
            PList l = {0};
            if (cur()->type != T_RBRACK) {
                for (;;) {
                    pl_add(&l, parse_expr());
                    if (cur()->type == T_COMMA) { adv(); continue; }
                    break;
                }
            }
            expect(T_RBRACK);
            Expr *e = new_expr(E_ARRAY, line);
            e->nargs = l.n;
            e->args = (Expr **)l.v;
            return e;
        }
        default:
            syn_error(t->line);
    }
    return NULL;
}

static Expr *parse_postfix(void) {
    Expr *e = parse_primary();
    while (cur()->type == T_LBRACK) {
        int line = cur()->line;
        adv();
        Expr *idx = parse_expr();
        expect(T_RBRACK);
        Expr *n = new_expr(E_INDEX, line);
        n->a = e;
        n->b = idx;
        e = n;
    }
    return e;
}

static Expr *parse_unary(void) {
    Tok *t = cur();
    if (t->type == T_MINUS || t->type == T_NOT) {
        int op = t->type, line = t->line;
        adv();
        Expr *a = parse_unary();
        Expr *e = new_expr(E_UNARY, line);
        e->op = op;
        e->a = a;
        return e;
    }
    return parse_postfix();
}

static Expr *parse_product(void) {
    Expr *l = parse_unary();
    while (cur()->type == T_STAR || cur()->type == T_SLASH || cur()->type == T_PERCENT) {
        Tok *t = cur();
        int op = t->type, line = t->line;
        adv();
        Expr *r = parse_unary();
        l = mk_bin(op, l, r, line);
    }
    return l;
}

static Expr *parse_sum(void) {
    Expr *l = parse_product();
    while (cur()->type == T_PLUS || cur()->type == T_MINUS) {
        Tok *t = cur();
        int op = t->type, line = t->line;
        adv();
        Expr *r = parse_product();
        l = mk_bin(op, l, r, line);
    }
    return l;
}

static Expr *parse_relation(void) {
    Expr *l = parse_sum();
    int ty = cur()->type;
    if (ty == T_LT || ty == T_LE || ty == T_GT || ty == T_GE) {
        int line = cur()->line;
        adv();
        Expr *r = parse_sum();
        l = mk_bin(ty, l, r, line);
    }
    return l;
}

static Expr *parse_equality(void) {
    Expr *l = parse_relation();
    int ty = cur()->type;
    if (ty == T_EQEQ || ty == T_NEQ) {
        int line = cur()->line;
        adv();
        Expr *r = parse_relation();
        l = mk_bin(ty, l, r, line);
    }
    return l;
}

static Expr *parse_and(void) {
    Expr *l = parse_equality();
    while (cur()->type == T_ANDAND) {
        int line = cur()->line;
        adv();
        Expr *r = parse_equality();
        l = mk_bin(T_ANDAND, l, r, line);
    }
    return l;
}

static Expr *parse_expr(void) {
    Expr *l = parse_and();
    while (cur()->type == T_OROR) {
        int line = cur()->line;
        adv();
        Expr *r = parse_and();
        l = mk_bin(T_OROR, l, r, line);
    }
    return l;
}

static Stmt *parse_statement(void);

static Stmt *parse_block(void) {
    int saved = push_block();
    expect(T_LBRACE);
    PList l = {0};
    while (cur()->type != T_RBRACE) pl_add(&l, parse_statement());
    adv();
    pop_block(saved);
    Stmt *b = new_stmt(S_BLOCK, 0);
    b->body = (Stmt **)l.v;
    b->nbody = l.n;
    return b;
}

static Stmt *parse_if(void) {
    int line = cur()->line;
    adv();
    expect(T_LPAREN);
    Expr *c = parse_expr();
    expect(T_RPAREN);
    Stmt *s = new_stmt(S_IF, line);
    s->e = c;
    s->s1 = parse_block();
    if (cur()->type == T_ELSE) {
        adv();
        if (cur()->type == T_IF) s->s2 = parse_if();
        else s->s2 = parse_block();
    }
    return s;
}

static int is_target(Expr *e) {
    if (e->paren) return 0;
    while (e->kind == E_INDEX) {
        e = e->a;
        if (e->paren) return 0;
    }
    return e->kind == E_VAR;
}

static Stmt *parse_statement(void) {
    Tok *t = cur();
    switch (t->type) {
        case T_LET: {
            int line = t->line;
            adv();
            Tok *id = cur();
            if (id->type != T_IDENT) syn_error(id->line);
            check_dup(id->sym, id->line);
            add_decl(id->sym);
            adv();
            expect(T_ASSIGN);
            Expr *e = parse_expr();
            expect(T_SEMI);
            Stmt *s = new_stmt(S_LET, line);
            s->sym = id->sym;
            s->e = e;
            return s;
        }
        case T_PRINT: {
            int line = t->line;
            adv();
            Expr *e = parse_expr();
            expect(T_SEMI);
            Stmt *s = new_stmt(S_PRINT, line);
            s->e = e;
            return s;
        }
        case T_IF:
            return parse_if();
        case T_WHILE: {
            int line = t->line;
            adv();
            expect(T_LPAREN);
            Expr *c = parse_expr();
            expect(T_RPAREN);
            loop_depth++;
            Stmt *body = parse_block();
            loop_depth--;
            Stmt *s = new_stmt(S_WHILE, line);
            s->e = c;
            s->s1 = body;
            return s;
        }
        case T_BREAK: {
            if (loop_depth == 0) syn_error(t->line);
            int line = t->line;
            adv();
            expect(T_SEMI);
            return new_stmt(S_BREAK, line);
        }
        case T_CONTINUE: {
            if (loop_depth == 0) syn_error(t->line);
            int line = t->line;
            adv();
            expect(T_SEMI);
            return new_stmt(S_CONTINUE, line);
        }
        case T_RETURN: {
            if (!in_func) syn_error(t->line);
            int line = t->line;
            adv();
            Expr *e = NULL;
            if (cur()->type != T_SEMI) e = parse_expr();
            expect(T_SEMI);
            Stmt *s = new_stmt(S_RETURN, line);
            s->e = e;
            return s;
        }
        case T_LBRACE:
            return parse_block();
        default:
            break;
    }
    /* expression statement or assignment */
    Expr *e = parse_expr();
    if (cur()->type == T_ASSIGN) {
        if (!is_target(e)) syn_error(cur()->line);
        adv();
        int cnt = 0;
        for (Expr *x = e; x->kind == E_INDEX; x = x->a) cnt++;
        Expr **idx = malloc(sizeof(Expr *) * (cnt + 1));
        int *lines = malloc(sizeof(int) * (cnt + 1));
        Expr *x = e;
        for (int k = cnt - 1; k >= 0; k--) {
            idx[k] = x->b;
            lines[k] = x->line;
            x = x->a;
        }
        Expr *rhs = parse_expr();
        expect(T_SEMI);
        Stmt *s = new_stmt(S_ASSIGN, x->line);
        s->sym = x->sym;
        s->idx = idx;
        s->idxline = lines;
        s->nidx = cnt;
        s->e = rhs;
        return s;
    }
    expect(T_SEMI);
    Stmt *s = new_stmt(S_EXPR, e->line);
    s->e = e;
    return s;
}

static void parse_funcdef(void) {
    adv(); /* fn */
    Tok *id = cur();
    if (id->type != T_IDENT) syn_error(id->line);
    if (fn_of[id->sym] >= 0) syn_error(id->line);
    int fsym = id->sym;
    int fline = id->line;
    adv();
    expect(T_LPAREN);
    int saved = push_block();
    if (cur()->type == T_IDENT) {
        for (;;) {
            Tok *p = cur();
            check_dup(p->sym, p->line);
            add_decl(p->sym);
            adv();
            if (cur()->type == T_COMMA) {
                adv();
                if (cur()->type != T_IDENT) syn_error(cur()->line);
                continue;
            }
            break;
        }
    }
    expect(T_RPAREN);
    int np = ndecl - cur_blk;
    int *params = malloc(sizeof(int) * (np + 1));
    memcpy(params, decl + cur_blk, sizeof(int) * np);
    if (nfuncs == fcap) {
        fcap = fcap ? fcap * 2 : 16;
        funcs = realloc(funcs, sizeof(Func) * fcap);
    }
    int fi = nfuncs++;
    funcs[fi].nparams = np;
    funcs[fi].params = params;
    funcs[fi].body = NULL;
    fn_of[fsym] = fi;

    int old_loop = loop_depth, old_in = in_func;
    loop_depth = 0;
    in_func = 1;
    expect(T_LBRACE);
    PList l = {0};
    while (cur()->type != T_RBRACE) pl_add(&l, parse_statement());
    adv();
    loop_depth = old_loop;
    in_func = old_in;
    pop_block(saved);
    Stmt *body = new_stmt(S_BLOCK, fline);
    body->body = (Stmt **)l.v;
    body->nbody = l.n;
    funcs[fi].body = body;
}

/* ---------- runtime ---------- */

typedef struct Arr Arr;
typedef struct { int isarr; int64_t i; Arr *a; } Val;
struct Arr { int64_t n; Val *e; };

typedef struct { int sym; Val v; } Var;
static Var *vars = NULL;
static int nvars = 0, vcap = 0;
static int cur_base = 0;
static int depth = 0;
static Val retval;

enum { ST_NORMAL, ST_BREAK, ST_CONTINUE, ST_RETURN };

static void rt_error(int line, const char *kind) {
    printf("RUNTIME ERROR line %d: %s\n", line, kind);
    exit(0);
}

static Val mkint(int64_t x) { Val v; v.isarr = 0; v.i = x; v.a = NULL; return v; }
static Val mkarr(Arr *a) { Val v; v.isarr = 1; v.i = 0; v.a = a; return v; }

static Arr *newarr(int64_t n) {
    Arr *a = malloc(sizeof *a);
    a->n = n;
    a->e = n > 0 ? calloc((size_t)n, sizeof(Val)) : NULL;
    return a;
}

static void push_var(int sym, Val v) {
    if (nvars == vcap) {
        vcap = vcap ? vcap * 2 : 256;
        vars = realloc(vars, sizeof(Var) * vcap);
    }
    vars[nvars].sym = sym;
    vars[nvars].v = v;
    nvars++;
}

static int find_var(int sym, int line) {
    for (int i = nvars - 1; i >= cur_base; i--)
        if (vars[i].sym == sym) return i;
    rt_error(line, "undefined variable");
    return -1;
}

static Val index_get(Val b, Val i, int line) {
    if (!b.isarr || i.isarr) rt_error(line, "type error");
    if (i.i < 0 || i.i >= b.a->n) rt_error(line, "index out of range");
    return b.a->e[i.i];
}

static Val eval(Expr *e);
static int exec_stmts(Stmt **list, int n);

static Val eval_bin(Expr *e) {
    if (e->op == T_ANDAND || e->op == T_OROR) {
        Val l = eval(e->a);
        if (l.isarr) rt_error(e->line, "type error");
        if (e->op == T_ANDAND) {
            if (l.i == 0) return mkint(0);
        } else {
            if (l.i != 0) return mkint(1);
        }
        Val r = eval(e->b);
        if (r.isarr) rt_error(e->line, "type error");
        return mkint(r.i != 0);
    }
    Val l = eval(e->a);
    Val r = eval(e->b);
    if (e->op == T_EQEQ || e->op == T_NEQ) {
        if (l.isarr != r.isarr) rt_error(e->line, "type error");
        int eq = l.isarr ? (l.a == r.a) : (l.i == r.i);
        return mkint(e->op == T_EQEQ ? eq : !eq);
    }
    if (l.isarr || r.isarr) rt_error(e->line, "type error");
    int64_t x = l.i, y = r.i, res;
    switch (e->op) {
        case T_PLUS:
            if (__builtin_add_overflow(x, y, &res)) rt_error(e->line, "overflow");
            return mkint(res);
        case T_MINUS:
            if (__builtin_sub_overflow(x, y, &res)) rt_error(e->line, "overflow");
            return mkint(res);
        case T_STAR:
            if (__builtin_mul_overflow(x, y, &res)) rt_error(e->line, "overflow");
            return mkint(res);
        case T_SLASH:
            if (y == 0) rt_error(e->line, "division by zero");
            if (x == INT64_MIN && y == -1) rt_error(e->line, "overflow");
            return mkint(x / y);
        case T_PERCENT:
            if (y == 0) rt_error(e->line, "division by zero");
            if (y == -1) return mkint(0);
            return mkint(x % y);
        case T_LT: return mkint(x < y);
        case T_LE: return mkint(x <= y);
        case T_GT: return mkint(x > y);
        case T_GE: return mkint(x >= y);
        default: break;
    }
    return mkint(0);
}

static Val call_fn(Expr *e) {
    int fi = fn_of[e->sym];
    if (fi < 0) rt_error(e->line, "undefined function");
    Func *f = &funcs[fi];
    if (e->nargs != f->nparams) rt_error(e->line, "wrong argument count");
    Val *av = malloc(sizeof(Val) * (e->nargs + 1));
    for (int k = 0; k < e->nargs; k++) av[k] = eval(e->args[k]);
    if (depth >= 1000) rt_error(e->line, "stack overflow");
    depth++;
    int saved_base = cur_base;
    cur_base = nvars;
    for (int k = 0; k < f->nparams; k++) push_var(f->params[k], av[k]);
    free(av);
    int st = exec_stmts(f->body->body, f->body->nbody);
    Val res = (st == ST_RETURN) ? retval : mkint(0);
    nvars = cur_base;
    cur_base = saved_base;
    depth--;
    return res;
}

static Val eval(Expr *e) {
    switch (e->kind) {
        case E_INT:
            return mkint(e->ival);
        case E_VAR: {
            int vi = find_var(e->sym, e->line);
            return vars[vi].v;
        }
        case E_INDEX: {
            Val b = eval(e->a);
            Val i = eval(e->b);
            return index_get(b, i, e->line);
        }
        case E_CALL:
            return call_fn(e);
        case E_ARRAY: {
            Arr *a = newarr(e->nargs);
            for (int k = 0; k < e->nargs; k++) a->e[k] = eval(e->args[k]);
            return mkarr(a);
        }
        case E_NEW: {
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
        case E_UNARY: {
            Val v = eval(e->a);
            if (v.isarr) rt_error(e->line, "type error");
            if (e->op == T_MINUS) {
                if (v.i == INT64_MIN) rt_error(e->line, "overflow");
                return mkint(-v.i);
            }
            return mkint(v.i == 0);
        }
        case E_BIN:
            return eval_bin(e);
    }
    return mkint(0);
}

static Arr **pstk = NULL;
static int psp = 0, pscap = 0;

static int on_pstack(Arr *a) {
    for (int i = 0; i < psp; i++)
        if (pstk[i] == a) return 1;
    return 0;
}

static void print_arr(Arr *a) {
    putchar('[');
    if (psp == pscap) {
        pscap = pscap ? pscap * 2 : 64;
        pstk = realloc(pstk, sizeof(Arr *) * pscap);
    }
    pstk[psp++] = a;
    for (int64_t k = 0; k < a->n; k++) {
        if (k) fputs(", ", stdout);
        Val x = a->e[k];
        if (!x.isarr) printf("%lld", (long long)x.i);
        else if (on_pstack(x.a)) fputs("[...]", stdout);
        else print_arr(x.a);
    }
    psp--;
    putchar(']');
}

static void print_val(Val v) {
    if (!v.isarr) printf("%lld", (long long)v.i);
    else print_arr(v.a);
}

static int exec(Stmt *s);

static int exec_stmts(Stmt **list, int n) {
    for (int k = 0; k < n; k++) {
        int st = exec(list[k]);
        if (st != ST_NORMAL) return st;
    }
    return ST_NORMAL;
}

static int exec_block(Stmt *b) {
    int mark = nvars;
    int st = exec_stmts(b->body, b->nbody);
    nvars = mark;
    return st;
}

static int exec(Stmt *s) {
    switch (s->kind) {
        case S_LET: {
            Val v = eval(s->e);
            push_var(s->sym, v);
            return ST_NORMAL;
        }
        case S_ASSIGN: {
            int vi = find_var(s->sym, s->line);
            if (s->nidx == 0) {
                Val v = eval(s->e);
                vars[vi].v = v;
                return ST_NORMAL;
            }
            Val cur_v = vars[vi].v;
            for (int j = 0; j < s->nidx - 1; j++) {
                Val iv = eval(s->idx[j]);
                cur_v = index_get(cur_v, iv, s->idxline[j]);
            }
            Val kv = eval(s->idx[s->nidx - 1]);
            Val v = eval(s->e);
            int ln = s->idxline[s->nidx - 1];
            if (!cur_v.isarr) rt_error(ln, "type error");
            if (kv.isarr) rt_error(ln, "type error");
            if (kv.i < 0 || kv.i >= cur_v.a->n) rt_error(ln, "index out of range");
            cur_v.a->e[kv.i] = v;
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
            if (c.i != 0) return exec_block(s->s1);
            if (s->s2) return exec(s->s2);
            return ST_NORMAL;
        }
        case S_WHILE: {
            for (;;) {
                Val c = eval(s->e);
                if (c.isarr) rt_error(s->line, "type error");
                if (c.i == 0) break;
                int st = exec_block(s->s1);
                if (st == ST_BREAK) break;
                if (st == ST_RETURN) return st;
            }
            return ST_NORMAL;
        }
        case S_BREAK:
            return ST_BREAK;
        case S_CONTINUE:
            return ST_CONTINUE;
        case S_RETURN:
            if (s->e) retval = eval(s->e);
            else retval = mkint(0);
            return ST_RETURN;
        case S_BLOCK:
            return exec_block(s);
    }
    return ST_NORMAL;
}

int main(void) {
    size_t cap = 65536, n = 0;
    char *buf = malloc(cap);
    for (;;) {
        if (n == cap) { cap *= 2; buf = realloc(buf, cap); }
        size_t r = fread(buf + n, 1, cap - n, stdin);
        if (r == 0) break;
        n += r;
    }
    for (int i = 0; i < HSZ; i++) htab[i] = -1;
    lex(buf, n);

    fn_of = malloc(sizeof(int) * (nsym + 1));
    for (int i = 0; i < nsym + 1; i++) fn_of[i] = -1;
    decl = malloc(sizeof(int) * (ntok + 2));
    ndecl = 0;
    cur_blk = 0;

    PList top = {0};
    while (cur()->type != T_EOF) {
        if (cur()->type == T_FN) parse_funcdef();
        else pl_add(&top, parse_statement());
    }

    nvars = 0;
    cur_base = 0;
    exec_stmts((Stmt **)top.v, top.n);
    fflush(stdout);
    return 0;
}
```