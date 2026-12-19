The bug was in indexed assignment. The intermediate step kept a pointer to the array slot (`m[0]`) rather than the array it held. When `swap` then replaced that slot, the final store went into the new array instead of the one the target had been resolved to. The fix copies the intermediate array reference as a value, so the store goes into the array that was current when the index path was evaluated.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <inttypes.h>

static void *xmalloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) exit(1);
    return p;
}

/* ---------------- input ---------------- */
static char *src = NULL;
static size_t srclen = 0;

static void read_all(void) {
    size_t cap = 65536;
    src = xmalloc(cap);
    srclen = 0;
    for (;;) {
        size_t r = fread(src + srclen, 1, cap - srclen, stdin);
        srclen += r;
        if (r == 0) break;
        if (srclen == cap) {
            cap *= 2;
            src = realloc(src, cap);
            if (!src) exit(1);
        }
    }
}

/* ---------------- tokens ---------------- */
enum {
    TK_EOF, TK_INVALID, TK_INT, TK_IDENT,
    TK_FN, TK_LET, TK_IF, TK_ELSE, TK_WHILE, TK_BREAK, TK_CONTINUE, TK_RETURN,
    TK_PRINT, TK_ARRAY, TK_LEN,
    TK_PLUS, TK_MINUS, TK_STAR, TK_SLASH, TK_PERCENT,
    TK_EQ, TK_NE, TK_LT, TK_LE, TK_GT, TK_GE, TK_AND, TK_OR, TK_NOT, TK_ASSIGN,
    TK_LPAREN, TK_RPAREN, TK_LBRACK, TK_RBRACK, TK_LBRACE, TK_RBRACE, TK_COMMA, TK_SEMI
};

typedef struct { int type; int line; int64_t val; char *text; } Token;
static Token *toks = NULL;
static int ntok = 0, P = 0;

static int is_alpha(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
static int is_digit(char c) { return c >= '0' && c <= '9'; }

static int kw_type(const char *s) {
    static const struct { const char *k; int t; } kws[] = {
        {"fn", TK_FN}, {"let", TK_LET}, {"if", TK_IF}, {"else", TK_ELSE},
        {"while", TK_WHILE}, {"break", TK_BREAK}, {"continue", TK_CONTINUE},
        {"return", TK_RETURN}, {"print", TK_PRINT}, {"array", TK_ARRAY}, {"len", TK_LEN},
    };
    for (size_t i = 0; i < sizeof kws / sizeof kws[0]; i++)
        if (strcmp(kws[i].k, s) == 0) return kws[i].t;
    return TK_IDENT;
}

static void lex(void) {
    size_t cap = srclen + 2;
    toks = xmalloc(sizeof(Token) * cap);
    ntok = 0;
    size_t p = 0;
    int line = 1;
    while (p < srclen) {
        char c = src[p];
        if (c == '\n') { line++; p++; continue; }
        if (c == ' ' || c == '\t' || c == '\r' || c == '\f' || c == '\v') { p++; continue; }
        if (c == '#') { while (p < srclen && src[p] != '\n') p++; continue; }
        Token t;
        t.line = line; t.val = 0; t.text = NULL; t.type = TK_INVALID;
        if (is_digit(c)) {
            int bad = 0;
            int64_t v = 0;
            while (p < srclen && is_digit(src[p])) {
                int d = src[p] - '0';
                if (!bad) {
                    if (v > (INT64_MAX - d) / 10) bad = 1;
                    else v = v * 10 + d;
                }
                p++;
            }
            t.type = bad ? TK_INVALID : TK_INT;
            t.val = v;
        } else if (is_alpha(c)) {
            size_t s = p;
            while (p < srclen && (is_alpha(src[p]) || is_digit(src[p]))) p++;
            size_t len = p - s;
            char *name = xmalloc(len + 1);
            memcpy(name, src + s, len);
            name[len] = 0;
            t.type = kw_type(name);
            t.text = name;
        } else {
            char two = (p + 1 < srclen) ? src[p + 1] : 0;
            int len = 1;
            switch (c) {
            case '+': t.type = TK_PLUS; break;
            case '-': t.type = TK_MINUS; break;
            case '*': t.type = TK_STAR; break;
            case '/': t.type = TK_SLASH; break;
            case '%': t.type = TK_PERCENT; break;
            case '=': if (two == '=') { t.type = TK_EQ; len = 2; } else t.type = TK_ASSIGN; break;
            case '!': if (two == '=') { t.type = TK_NE; len = 2; } else t.type = TK_NOT; break;
            case '<': if (two == '=') { t.type = TK_LE; len = 2; } else t.type = TK_LT; break;
            case '>': if (two == '=') { t.type = TK_GE; len = 2; } else t.type = TK_GT; break;
            case '&': if (two == '&') { t.type = TK_AND; len = 2; } break;
            case '|': if (two == '|') { t.type = TK_OR; len = 2; } break;
            case '(': t.type = TK_LPAREN; break;
            case ')': t.type = TK_RPAREN; break;
            case '[': t.type = TK_LBRACK; break;
            case ']': t.type = TK_RBRACK; break;
            case '{': t.type = TK_LBRACE; break;
            case '}': t.type = TK_RBRACE; break;
            case ',': t.type = TK_COMMA; break;
            case ';': t.type = TK_SEMI; break;
            default: break;
            }
            p += len;
        }
        toks[ntok++] = t;
    }
    toks[ntok].type = TK_EOF;
    toks[ntok].line = line;
    toks[ntok].val = 0;
    toks[ntok].text = NULL;
}

/* ---------------- AST ---------------- */
enum { E_INT, E_VAR, E_INDEX, E_BIN, E_AND, E_OR, E_NEG, E_NOT, E_CALL, E_ARR, E_NEW, E_LEN, E_PAREN };

typedef struct Expr Expr;
struct Expr {
    int kind;
    int line;
    int op;
    int64_t ival;
    char *name;
    Expr *a, *b;
    Expr **args;
    int nargs;
};

enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONT, S_RET, S_BLOCK };

typedef struct Stmt Stmt;
struct Stmt {
    int kind;
    int line;
    char *name;
    int nameline;
    Expr *e;
    Expr **idx;
    int *idxline;
    int nidx;
    Stmt *body;
    Stmt *els;
    Stmt *next;
};

typedef struct { char *name; int nparams; char **params; Stmt *body; } Func;
static Func *funcs = NULL;
static int nfuncs = 0, capfuncs = 0;
static Stmt *top_head = NULL;

typedef struct NameNode { char *name; struct NameNode *next; } NameNode;
static NameNode *cur_names = NULL;
static int loop_depth = 0, func_depth = 0;

static Expr *new_expr(int kind, int line) {
    Expr *e = calloc(1, sizeof *e);
    if (!e) exit(1);
    e->kind = kind;
    e->line = line;
    return e;
}
static Stmt *new_stmt(int kind, int line) {
    Stmt *s = calloc(1, sizeof *s);
    if (!s) exit(1);
    s->kind = kind;
    s->line = line;
    return s;
}
static int name_in(NameNode *l, const char *s) {
    for (; l; l = l->next) if (strcmp(l->name, s) == 0) return 1;
    return 0;
}
static void name_add(NameNode **l, char *s) {
    NameNode *n = xmalloc(sizeof *n);
    n->name = s;
    n->next = *l;
    *l = n;
}

/* ---------------- parser ---------------- */
static void syn_err(int line) {
    printf("SYNTAX ERROR line %d\n", line);
    exit(0);
}
static void err_here(void) {
    if (toks[P].type == TK_EOF) syn_err(ntok > 0 ? toks[ntok - 1].line : 1);
    syn_err(toks[P].line);
}
static void adv(void) { if (toks[P].type != TK_EOF) P++; }
static void expect(int ty) {
    if (toks[P].type != ty) err_here();
    adv();
}

static Expr *parse_expr(void);
static Stmt *parse_block(NameNode *init);
static Stmt *parse_if(void);
static Stmt *parse_stmt(void);

static Expr **parse_args(int close, int *np) {
    int n = 0, cap = 4;
    Expr **arr = xmalloc(sizeof(Expr *) * cap);
    if (toks[P].type != close) {
        for (;;) {
            Expr *e = parse_expr();
            if (n == cap) {
                cap *= 2;
                arr = realloc(arr, sizeof(Expr *) * cap);
                if (!arr) exit(1);
            }
            arr[n++] = e;
            if (toks[P].type == TK_COMMA) { adv(); continue; }
            break;
        }
    }
    expect(close);
    *np = n;
    return arr;
}

static Expr *parse_primary(void) {
    Token t = toks[P];
    Expr *e;
    switch (t.type) {
    case TK_INT:
        adv();
        e = new_expr(E_INT, t.line);
        e->ival = t.val;
        return e;
    case TK_IDENT:
        adv();
        if (toks[P].type == TK_LPAREN) {
            adv();
            e = new_expr(E_CALL, t.line);
            e->name = t.text;
            e->args = parse_args(TK_RPAREN, &e->nargs);
            return e;
        }
        e = new_expr(E_VAR, t.line);
        e->name = t.text;
        return e;
    case TK_ARRAY:
    case TK_LEN:
        adv();
        expect(TK_LPAREN);
        e = new_expr(t.type == TK_ARRAY ? E_NEW : E_LEN, t.line);
        e->a = parse_expr();
        expect(TK_RPAREN);
        return e;
    case TK_LPAREN:
        adv();
        e = new_expr(E_PAREN, t.line);
        e->a = parse_expr();
        expect(TK_RPAREN);
        return e;
    case TK_LBRACK:
        adv();
        e = new_expr(E_ARR, t.line);
        e->args = parse_args(TK_RBRACK, &e->nargs);
        return e;
    default:
        err_here();
    }
    return NULL;
}

static Expr *parse_postfix(void) {
    Expr *e = parse_primary();
    while (toks[P].type == TK_LBRACK) {
        Token t = toks[P];
        adv();
        Expr *idx = parse_expr();
        expect(TK_RBRACK);
        Expr *n = new_expr(E_INDEX, t.line);
        n->a = e;
        n->b = idx;
        e = n;
    }
    return e;
}

static Expr *parse_unary(void) {
    if (toks[P].type == TK_MINUS || toks[P].type == TK_NOT) {
        Token t = toks[P];
        adv();
        Expr *e = new_expr(t.type == TK_MINUS ? E_NEG : E_NOT, t.line);
        e->a = parse_unary();
        return e;
    }
    return parse_postfix();
}

static Expr *mk_bin(int op, int line, Expr *l, Expr *r) {
    Expr *e = new_expr(E_BIN, line);
    e->op = op;
    e->a = l;
    e->b = r;
    return e;
}

static Expr *parse_product(void) {
    Expr *l = parse_unary();
    while (toks[P].type == TK_STAR || toks[P].type == TK_SLASH || toks[P].type == TK_PERCENT) {
        Token t = toks[P];
        adv();
        Expr *r = parse_unary();
        l = mk_bin(t.type, t.line, l, r);
    }
    return l;
}

static Expr *parse_sum(void) {
    Expr *l = parse_product();
    while (toks[P].type == TK_PLUS || toks[P].type == TK_MINUS) {
        Token t = toks[P];
        adv();
        Expr *r = parse_product();
        l = mk_bin(t.type, t.line, l, r);
    }
    return l;
}

static Expr *parse_relation(void) {
    Expr *l = parse_sum();
    int t = toks[P].type;
    if (t == TK_LT || t == TK_LE || t == TK_GT || t == TK_GE) {
        Token tk = toks[P];
        adv();
        Expr *r = parse_sum();
        l = mk_bin(tk.type, tk.line, l, r);
    }
    return l;
}

static Expr *parse_equality(void) {
    Expr *l = parse_relation();
    int t = toks[P].type;
    if (t == TK_EQ || t == TK_NE) {
        Token tk = toks[P];
        adv();
        Expr *r = parse_relation();
        l = mk_bin(tk.type, tk.line, l, r);
    }
    return l;
}

static Expr *parse_and(void) {
    Expr *l = parse_equality();
    while (toks[P].type == TK_AND) {
        Token t = toks[P];
        adv();
        Expr *r = parse_equality();
        Expr *e = new_expr(E_AND, t.line);
        e->a = l;
        e->b = r;
        l = e;
    }
    return l;
}

static Expr *parse_expr(void) {
    Expr *l = parse_and();
    while (toks[P].type == TK_OR) {
        Token t = toks[P];
        adv();
        Expr *r = parse_and();
        Expr *e = new_expr(E_OR, t.line);
        e->a = l;
        e->b = r;
        l = e;
    }
    return l;
}

static Stmt *parse_block(NameNode *init) {
    expect(TK_LBRACE);
    NameNode *saved = cur_names;
    cur_names = init;
    Stmt *head = NULL, **tp = &head;
    while (toks[P].type != TK_RBRACE) {
        Stmt *s = parse_stmt();
        *tp = s;
        tp = &s->next;
    }
    adv();
    cur_names = saved;
    return head;
}

static Stmt *parse_if(void) {
    Token t = toks[P];
    adv();
    expect(TK_LPAREN);
    Expr *cond = parse_expr();
    expect(TK_RPAREN);
    Stmt *body = parse_block(NULL);
    Stmt *s = new_stmt(S_IF, t.line);
    s->e = cond;
    s->body = body;
    if (toks[P].type == TK_ELSE) {
        adv();
        if (toks[P].type == TK_IF) {
            s->els = parse_if();
        } else if (toks[P].type == TK_LBRACE) {
            Stmt *b = new_stmt(S_BLOCK, toks[P].line);
            b->body = parse_block(NULL);
            s->els = b;
        } else {
            err_here();
        }
    }
    return s;
}

static Stmt *parse_stmt(void) {
    Token t = toks[P];
    switch (t.type) {
    case TK_LET: {
        adv();
        if (toks[P].type != TK_IDENT) err_here();
        Token nt = toks[P];
        if (name_in(cur_names, nt.text)) syn_err(nt.line);
        adv();
        expect(TK_ASSIGN);
        Expr *e = parse_expr();
        expect(TK_SEMI);
        name_add(&cur_names, nt.text);
        Stmt *s = new_stmt(S_LET, t.line);
        s->name = nt.text;
        s->e = e;
        return s;
    }
    case TK_PRINT: {
        adv();
        Expr *e = parse_expr();
        expect(TK_SEMI);
        Stmt *s = new_stmt(S_PRINT, t.line);
        s->e = e;
        return s;
    }
    case TK_IF:
        return parse_if();
    case TK_WHILE: {
        adv();
        expect(TK_LPAREN);
        Expr *c = parse_expr();
        expect(TK_RPAREN);
        loop_depth++;
        Stmt *body = parse_block(NULL);
        loop_depth--;
        Stmt *s = new_stmt(S_WHILE, t.line);
        s->e = c;
        s->body = body;
        return s;
    }
    case TK_BREAK:
    case TK_CONTINUE: {
        if (loop_depth == 0) syn_err(t.line);
        adv();
        expect(TK_SEMI);
        return new_stmt(t.type == TK_BREAK ? S_BREAK : S_CONT, t.line);
    }
    case TK_RETURN: {
        if (func_depth == 0) syn_err(t.line);
        adv();
        Expr *e = NULL;
        if (toks[P].type != TK_SEMI) e = parse_expr();
        expect(TK_SEMI);
        Stmt *s = new_stmt(S_RET, t.line);
        s->e = e;
        return s;
    }
    case TK_LBRACE: {
        Stmt *body = parse_block(NULL);
        Stmt *s = new_stmt(S_BLOCK, t.line);
        s->body = body;
        return s;
    }
    default:
        break;
    }
    Expr *e = parse_expr();
    if (toks[P].type == TK_ASSIGN) {
        int aline = toks[P].line;
        Expr *x = e;
        int n = 0;
        while (x->kind == E_INDEX) { n++; x = x->a; }
        if (x->kind != E_VAR) syn_err(aline);
        adv();
        Stmt *s = new_stmt(S_ASSIGN, t.line);
        s->name = x->name;
        s->nameline = x->line;
        s->nidx = n;
        s->idx = xmalloc(sizeof(Expr *) * (n ? n : 1));
        s->idxline = xmalloc(sizeof(int) * (n ? n : 1));
        Expr *y = e;
        for (int j = n - 1; j >= 0; j--) {
            s->idx[j] = y->b;
            s->idxline[j] = y->line;
            y = y->a;
        }
        s->e = parse_expr();
        expect(TK_SEMI);
        return s;
    }
    expect(TK_SEMI);
    Stmt *s = new_stmt(S_EXPR, t.line);
    s->e = e;
    return s;
}

static void parse_funcdef(void) {
    adv(); /* fn */
    if (toks[P].type != TK_IDENT) err_here();
    Token nt = toks[P];
    for (int i = 0; i < nfuncs; i++)
        if (strcmp(funcs[i].name, nt.text) == 0) syn_err(nt.line);
    adv();
    expect(TK_LPAREN);
    NameNode *params = NULL;
    char **plist = NULL;
    int np = 0, pcap = 0;
    if (toks[P].type == TK_IDENT) {
        for (;;) {
            if (toks[P].type != TK_IDENT) err_here();
            Token pt = toks[P];
            if (name_in(params, pt.text)) syn_err(pt.line);
            name_add(&params, pt.text);
            if (np == pcap) {
                pcap = pcap ? pcap * 2 : 4;
                plist = realloc(plist, sizeof(char *) * pcap);
                if (!plist) exit(1);
            }
            plist[np++] = pt.text;
            adv();
            if (toks[P].type == TK_COMMA) { adv(); continue; }
            break;
        }
    }
    expect(TK_RPAREN);
    func_depth = 1;
    loop_depth = 0;
    Stmt *body = parse_block(params);
    func_depth = 0;
    loop_depth = 0;
    if (nfuncs == capfuncs) {
        capfuncs = capfuncs ? capfuncs * 2 : 8;
        funcs = realloc(funcs, sizeof(Func) * capfuncs);
        if (!funcs) exit(1);
    }
    funcs[nfuncs].name = nt.text;
    funcs[nfuncs].nparams = np;
    funcs[nfuncs].params = plist;
    funcs[nfuncs].body = body;
    nfuncs++;
}

static void parse_program(void) {
    cur_names = NULL;
    Stmt **tp = &top_head;
    while (toks[P].type != TK_EOF) {
        if (toks[P].type == TK_FN) {
            parse_funcdef();
        } else {
            Stmt *s = parse_stmt();
            *tp = s;
            tp = &s->next;
        }
    }
}

/* ---------------- runtime ---------------- */
typedef struct Arr Arr;
typedef struct Value { int isarr; int64_t i; Arr *a; } Value;
struct Arr { int64_t n; Value *d; };

typedef struct Var { char *name; Value val; struct Var *next; } Var;
typedef struct Scope { Var *vars; struct Scope *parent; } Scope;

enum { ST_NORMAL, ST_BREAK, ST_CONT, ST_RET };
static Value retval;
static int call_depth = 0;

static int exec_list(Stmt *s, Scope *sc);
static int exec(Stmt *s, Scope *sc);

static Value mkint(int64_t x) { Value v; v.isarr = 0; v.i = x; v.a = NULL; return v; }
static Value mkarr(Arr *a) { Value v; v.isarr = 1; v.i = 0; v.a = a; return v; }

static void rt_err(int line, const char *kind) {
    printf("RUNTIME ERROR line %d: %s\n", line, kind);
    exit(0);
}

static Var *lookup(Scope *sc, const char *name) {
    for (; sc; sc = sc->parent)
        for (Var *v = sc->vars; v; v = v->next)
            if (strcmp(v->name, name) == 0) return v;
    return NULL;
}

static void free_vars(Scope *sc) {
    Var *v = sc->vars;
    while (v) {
        Var *n = v->next;
        free(v);
        v = n;
    }
    sc->vars = NULL;
}

static Value *index_ptr(Value *base, Value *idx, int line) {
    if (!base->isarr || idx->isarr) rt_err(line, "type error");
    if (idx->i < 0 || idx->i >= base->a->n) rt_err(line, "index out of range");
    return &base->a->d[idx->i];
}

static Value binop(int op, Value l, Value r, int line) {
    if (op == TK_EQ || op == TK_NE) {
        int eq;
        if (l.isarr != r.isarr) rt_err(line, "type error");
        eq = l.isarr ? (l.a == r.a) : (l.i == r.i);
        return mkint(op == TK_EQ ? eq : !eq);
    }
    if (l.isarr || r.isarr) rt_err(line, "type error");
    int64_t a = l.i, b = r.i, x;
    switch (op) {
    case TK_PLUS:
        if (__builtin_add_overflow(a, b, &x)) rt_err(line, "overflow");
        return mkint(x);
    case TK_MINUS:
        if (__builtin_sub_overflow(a, b, &x)) rt_err(line, "overflow");
        return mkint(x);
    case TK_STAR:
        if (__builtin_mul_overflow(a, b, &x)) rt_err(line, "overflow");
        return mkint(x);
    case TK_SLASH:
        if (b == 0) rt_err(line, "division by zero");
        if (a == INT64_MIN && b == -1) rt_err(line, "overflow");
        return mkint(a / b);
    case TK_PERCENT:
        if (b == 0) rt_err(line, "division by zero");
        if (b == -1) return mkint(0);
        return mkint(a % b);
    case TK_LT: return mkint(a < b);
    case TK_LE: return mkint(a <= b);
    case TK_GT: return mkint(a > b);
    case TK_GE: return mkint(a >= b);
    default: break;
    }
    return mkint(0);
}

static Func *find_func(const char *name) {
    for (int i = 0; i < nfuncs; i++)
        if (strcmp(funcs[i].name, name) == 0) return &funcs[i];
    return NULL;
}

static Value call_func(Func *f, Value *args, int n) {
    Scope fs;
    fs.parent = NULL;
    fs.vars = NULL;
    for (int i = 0; i < n; i++) {
        Var *v = xmalloc(sizeof *v);
        v->name = f->params[i];
        v->val = args[i];
        v->next = fs.vars;
        fs.vars = v;
    }
    call_depth++;
    int st = exec_list(f->body, &fs);
    call_depth--;
    free_vars(&fs);
    if (st == ST_RET) return retval;
    return mkint(0);
}

static Value eval(Expr *e, Scope *sc) {
    switch (e->kind) {
    case E_INT:
        return mkint(e->ival);
    case E_VAR: {
        Var *v = lookup(sc, e->name);
        if (!v) rt_err(e->line, "undefined variable");
        return v->val;
    }
    case E_PAREN:
        return eval(e->a, sc);
    case E_INDEX: {
        Value b = eval(e->a, sc);
        Value i = eval(e->b, sc);
        Value *p = index_ptr(&b, &i, e->line);
        return *p;
    }
    case E_BIN: {
        Value l = eval(e->a, sc);
        Value r = eval(e->b, sc);
        return binop(e->op, l, r, e->line);
    }
    case E_AND: {
        Value l = eval(e->a, sc);
        if (l.isarr) rt_err(e->line, "type error");
        if (l.i == 0) return mkint(0);
        Value r = eval(e->b, sc);
        if (r.isarr) rt_err(e->line, "type error");
        return mkint(r.i != 0);
    }
    case E_OR: {
        Value l = eval(e->a, sc);
        if (l.isarr) rt_err(e->line, "type error");
        if (l.i != 0) return mkint(1);
        Value r = eval(e->b, sc);
        if (r.isarr) rt_err(e->line, "type error");
        return mkint(r.i != 0);
    }
    case E_NEG: {
        Value v = eval(e->a, sc);
        if (v.isarr) rt_err(e->line, "type error");
        if (v.i == INT64_MIN) rt_err(e->line, "overflow");
        return mkint(-v.i);
    }
    case E_NOT: {
        Value v = eval(e->a, sc);
        if (v.isarr) rt_err(e->line, "type error");
        return mkint(v.i == 0);
    }
    case E_CALL: {
        Func *f = find_func(e->name);
        if (!f) rt_err(e->line, "undefined function");
        if (e->nargs != f->nparams) rt_err(e->line, "wrong argument count");
        int n = e->nargs;
        Value *args = xmalloc(sizeof(Value) * (n ? n : 1));
        for (int i = 0; i < n; i++) args[i] = eval(e->args[i], sc);
        if (call_depth >= 1000) rt_err(e->line, "stack overflow");
        Value r = call_func(f, args, n);
        free(args);
        return r;
    }
    case E_ARR: {
        int n = e->nargs;
        Arr *a = xmalloc(sizeof *a);
        a->n = n;
        a->d = xmalloc(sizeof(Value) * (n ? n : 1));
        for (int i = 0; i < n; i++) a->d[i] = eval(e->args[i], sc);
        return mkarr(a);
    }
    case E_NEW: {
        Value v = eval(e->a, sc);
        if (v.isarr) rt_err(e->line, "type error");
        if (v.i < 0) rt_err(e->line, "negative size");
        Arr *a = xmalloc(sizeof *a);
        a->n = v.i;
        a->d = calloc(v.i ? (size_t)v.i : 1, sizeof(Value));
        if (!a->d) exit(1);
        return mkarr(a);
    }
    case E_LEN: {
        Value v = eval(e->a, sc);
        if (!v.isarr) rt_err(e->line, "type error");
        return mkint(v.a->n);
    }
    }
    return mkint(0);
}

static Arr **pstack = NULL;
static int psp = 0, pcap = 0;

static void print_val(Value v) {
    if (!v.isarr) {
        printf("%" PRId64, v.i);
        return;
    }
    for (int k = 0; k < psp; k++)
        if (pstack[k] == v.a) { fputs("[...]", stdout); return; }
    if (psp == pcap) {
        pcap = pcap ? pcap * 2 : 16;
        pstack = realloc(pstack, sizeof(Arr *) * pcap);
        if (!pstack) exit(1);
    }
    pstack[psp++] = v.a;
    putchar('[');
    for (int64_t i = 0; i < v.a->n; i++) {
        if (i) fputs(", ", stdout);
        print_val(v.a->d[i]);
    }
    putchar(']');
    psp--;
}

static int exec_block(Stmt *body, Scope *parent) {
    Scope ns;
    ns.parent = parent;
    ns.vars = NULL;
    int st = exec_list(body, &ns);
    free_vars(&ns);
    return st;
}

static int exec_list(Stmt *s, Scope *sc) {
    for (; s; s = s->next) {
        int st = exec(s, sc);
        if (st != ST_NORMAL) return st;
    }
    return ST_NORMAL;
}

static int exec(Stmt *s, Scope *sc) {
    switch (s->kind) {
    case S_LET: {
        Value v = eval(s->e, sc);
        Var *nv = xmalloc(sizeof *nv);
        nv->name = s->name;
        nv->val = v;
        nv->next = sc->vars;
        sc->vars = nv;
        return ST_NORMAL;
    }
    case S_ASSIGN: {
        Var *var = lookup(sc, s->name);
        if (!var) rt_err(s->nameline, "undefined variable");
        int n = s->nidx;
        if (n == 0) {
            Value rhs = eval(s->e, sc);
            var->val = rhs;
            return ST_NORMAL;
        }
        /* cur holds the array reference (by value) reached so far */
        Value curv = var->val;
        for (int j = 0; j < n - 1; j++) {
            Value ix = eval(s->idx[j], sc);
            Value *p = index_ptr(&curv, &ix, s->idxline[j]);
            curv = *p;
        }
        Value ik = eval(s->idx[n - 1], sc);
        Value rhs = eval(s->e, sc);
        int line = s->idxline[n - 1];
        if (!curv.isarr || ik.isarr) rt_err(line, "type error");
        if (ik.i < 0 || ik.i >= curv.a->n) rt_err(line, "index out of range");
        curv.a->d[ik.i] = rhs;
        return ST_NORMAL;
    }
    case S_EXPR:
        eval(s->e, sc);
        return ST_NORMAL;
    case S_PRINT: {
        Value v = eval(s->e, sc);
        print_val(v);
        putchar('\n');
        return ST_NORMAL;
    }
    case S_IF: {
        Value c = eval(s->e, sc);
        if (c.isarr) rt_err(s->line, "type error");
        if (c.i != 0) return exec_block(s->body, sc);
        if (s->els) return exec(s->els, sc);
        return ST_NORMAL;
    }
    case S_WHILE: {
        for (;;) {
            Value c = eval(s->e, sc);
            if (c.isarr) rt_err(s->line, "type error");
            if (c.i == 0) break;
            int st = exec_block(s->body, sc);
            if (st == ST_BREAK) break;
            if (st == ST_RET) return st;
        }
        return ST_NORMAL;
    }
    case S_BREAK:
        return ST_BREAK;
    case S_CONT:
        return ST_CONT;
    case S_RET:
        if (s->e) {
            Value v = eval(s->e, sc);
            retval = v;
        } else {
            retval = mkint(0);
        }
        return ST_RET;
    case S_BLOCK:
        return exec_block(s->body, sc);
    }
    return ST_NORMAL;
}

int main(void) {
    read_all();
    lex();
    parse_program();
    Scope top;
    top.vars = NULL;
    top.parent = NULL;
    exec_list(top_head, &top);
    fflush(stdout);
    return 0;
}
```