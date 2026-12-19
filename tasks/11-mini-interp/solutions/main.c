/* Mini interpreter: a lexer, a recursive-descent parser that also enforces the
 * static rules, and a tree-walking evaluator. Syntax and runtime errors unwind
 * with longjmp. AST nodes and arrays are never freed: the process is short-lived. */
#include <inttypes.h>
#include <pthread.h>
#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_CALLS 1000
#define STACK_SIZE ((size_t)256 << 20) /* deep recursion needs a big native stack */

static void *xmalloc(size_t n) {
    void *p = calloc(1, n);
    if (!p) {
        fputs("out of memory\n", stderr);
        exit(1);
    }
    return p;
}

static void *xrealloc(void *p, size_t n) {
    p = realloc(p, n);
    if (!p) {
        fputs("out of memory\n", stderr);
        exit(1);
    }
    return p;
}

static char *read_all(size_t *len) {
    size_t cap = 1 << 16, n = 0, r;
    char *buf = xmalloc(cap + 1);
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            buf = xrealloc(buf, cap + 1);
        }
    }
    buf[n] = '\0';
    *len = n;
    return buf;
}

/* ---------------- Lexer ---------------- */

enum {
    T_END, T_INT, T_IDENT, T_INVALID,
    /* keywords, in the order of KEYWORDS */
    K_FN, K_LET, K_IF, K_ELSE, K_WHILE, K_BREAK, K_CONTINUE, K_RETURN, K_PRINT, K_ARRAY, K_LEN,
    /* operators and punctuation */
    O_PLUS, O_MINUS, O_STAR, O_SLASH, O_PERCENT, O_EQ, O_NE, O_LT, O_LE, O_GT, O_GE,
    O_AND, O_OR, O_NOT, O_ASSIGN, O_LPAREN, O_RPAREN, O_LBRACKET, O_RBRACKET,
    O_LBRACE, O_RBRACE, O_COMMA, O_SEMI
};

static const char *const KEYWORDS[] = {"fn", "let", "if", "else", "while", "break",
                                       "continue", "return", "print", "array", "len"};

typedef struct {
    int kind;
    int line;
    int64_t value; /* T_INT: the literal; T_IDENT: the interned name id */
} Token;

static Token *toks;
static int ntoks;

/* Identifier interning: open addressing over (pointer, length) slices of the source. */
#define NAME_SLOTS (1 << 16) /* more than twice the number of identifiers in 30 000 bytes */
static struct { const char *s; int len; int id; } name_slots[NAME_SLOTS];
static int nnames;

static int intern(const char *s, int len) {
    uint32_t h = 2166136261u;
    for (int i = 0; i < len; i++) h = (h ^ (unsigned char)s[i]) * 16777619u;
    for (uint32_t i = h & (NAME_SLOTS - 1);; i = (i + 1) & (NAME_SLOTS - 1)) {
        if (!name_slots[i].s) {
            name_slots[i].s = s;
            name_slots[i].len = len;
            name_slots[i].id = nnames;
            return nnames++;
        }
        if (name_slots[i].len == len && memcmp(name_slots[i].s, s, len) == 0) return name_slots[i].id;
    }
}

static int is_digit(char c) { return c >= '0' && c <= '9'; }
static int is_ident_start(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static int operator_kind(const char *s, int *width) {
    static const struct { const char *text; int kind; } two[] = {
        {"==", O_EQ}, {"!=", O_NE}, {"<=", O_LE}, {">=", O_GE}, {"&&", O_AND}, {"||", O_OR}};
    for (size_t i = 0; i < sizeof two / sizeof two[0]; i++) {
        if (s[0] == two[i].text[0] && s[1] == two[i].text[1]) {
            *width = 2;
            return two[i].kind;
        }
    }
    *width = 1;
    switch (s[0]) {
    case '+': return O_PLUS;
    case '-': return O_MINUS;
    case '*': return O_STAR;
    case '/': return O_SLASH;
    case '%': return O_PERCENT;
    case '<': return O_LT;
    case '>': return O_GT;
    case '!': return O_NOT;
    case '=': return O_ASSIGN;
    case '(': return O_LPAREN;
    case ')': return O_RPAREN;
    case '[': return O_LBRACKET;
    case ']': return O_RBRACKET;
    case '{': return O_LBRACE;
    case '}': return O_RBRACE;
    case ',': return O_COMMA;
    case ';': return O_SEMI;
    default: return T_INVALID;
    }
}

/* The source is NUL-terminated, so looking one byte ahead is always safe. */
static void lex(const char *src, size_t n) {
    toks = xmalloc((n + 1) * sizeof *toks);
    int line = 1;
    size_t i = 0;
    while (i < n) {
        char c = src[i];
        if (c == '\n') {
            line++;
            i++;
            continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') {
            i++;
            continue;
        }
        if (c == '#') {
            while (i < n && src[i] != '\n') i++;
            continue;
        }
        Token *t = &toks[ntoks++];
        t->line = line;
        if (is_digit(c)) {
            uint64_t v = 0;
            int too_big = 0;
            for (; is_digit(src[i]); i++) {
                unsigned d = (unsigned)(src[i] - '0');
                if (v > ((uint64_t)INT64_MAX - d) / 10) too_big = 1;
                else v = v * 10 + d;
            }
            t->kind = too_big ? T_INVALID : T_INT;
            t->value = (int64_t)v;
        } else if (is_ident_start(c)) {
            size_t start = i;
            while (is_ident_start(src[i]) || is_digit(src[i])) i++;
            int len = (int)(i - start);
            t->kind = T_IDENT;
            for (int k = 0; k < (int)(sizeof KEYWORDS / sizeof KEYWORDS[0]); k++) {
                if ((int)strlen(KEYWORDS[k]) == len && memcmp(KEYWORDS[k], src + start, len) == 0) {
                    t->kind = K_FN + k;
                }
            }
            if (t->kind == T_IDENT) t->value = intern(src + start, len);
        } else {
            int width;
            t->kind = operator_kind(src + i, &width);
            i += width;
        }
    }
    /* The end marker carries the line of the last token, where a premature end is reported. */
    toks[ntoks].kind = T_END;
    toks[ntoks].line = ntoks > 0 ? toks[ntoks - 1].line : 1;
}

/* ---------------- AST ---------------- */

enum { E_INT, E_VAR, E_CALL, E_ARRAY, E_LEN, E_LIST, E_INDEX, E_NEG, E_NOT, E_BINARY, E_AND, E_OR };

typedef struct Expr Expr;
struct Expr {
    int kind;
    int op;   /* E_BINARY: the operator token kind */
    int line; /* line of the token the expression's errors are reported at */
    int64_t value; /* E_INT */
    int name;      /* E_VAR, E_CALL */
    int count;     /* E_CALL, E_LIST: number of items */
    Expr *a, *b;   /* operands; E_INDEX is a[b]; E_CALL and E_LIST keep their items in a */
    Expr *next;    /* next argument or element */
};

enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };

typedef struct Stmt Stmt;
struct Stmt {
    int kind;
    int line;      /* the `if` / `while` keyword */
    int name;      /* S_LET */
    Expr *target;  /* S_ASSIGN: an E_VAR or a chain of E_INDEX over an E_VAR */
    Expr *expr;    /* value, condition, or return value (NULL for `return;`) */
    Stmt *body;    /* S_IF, S_WHILE, S_BLOCK */
    Stmt *orelse;  /* S_IF */
    Stmt *next;
};

typedef struct {
    int defined;
    int nparams;
    int *params;
    Stmt *body;
} Func;

static Func *funcs; /* indexed by name id */

/* ---------------- Parser ---------------- */

static int pos;
static jmp_buf syntax_jmp; /* on error, toks[pos] is the error token */
static int loop_depth, in_function;

/* Names declared in the open blocks; the innermost block's start at scope_start. */
static int *declared;
static int ndeclared, scope_start;

static _Noreturn void syntax_error(void) { longjmp(syntax_jmp, 1); }

static int peek(void) { return toks[pos].kind; }

static int accept(int kind) {
    if (toks[pos].kind != kind) return 0;
    pos++;
    return 1;
}

static void expect(int kind) {
    if (!accept(kind)) syntax_error();
}

/* Returns the token index of the identifier. */
static int expect_ident(void) {
    if (peek() != T_IDENT) syntax_error();
    return pos++;
}

static int open_scope(void) {
    int saved = scope_start;
    scope_start = ndeclared;
    return saved;
}

static void close_scope(int saved) {
    ndeclared = scope_start;
    scope_start = saved;
}

/* Declares the identifier at token `at` in the innermost scope (static rules 4 and 5). */
static int declare(int at) {
    int name = (int)toks[at].value;
    for (int i = scope_start; i < ndeclared; i++) {
        if (declared[i] == name) {
            pos = at;
            syntax_error();
        }
    }
    declared[ndeclared++] = name;
    return name;
}

static Expr *new_expr(int kind, int line) {
    Expr *e = xmalloc(sizeof *e);
    e->kind = kind;
    e->line = line;
    return e;
}

static Expr *new_binary(int kind, int op, int line, Expr *a, Expr *b) {
    Expr *e = new_expr(kind, line);
    e->op = op;
    e->a = a;
    e->b = b;
    return e;
}

static Expr *parse_expr(void);

/* Parses `[ args ] close` into the item list of e. */
static Expr *parse_items(Expr *e, int close) {
    if (accept(close)) return e;
    Expr **tail = &e->a;
    do {
        *tail = parse_expr();
        tail = &(*tail)->next;
        e->count++;
    } while (accept(O_COMMA));
    expect(close);
    return e;
}

static Expr *parse_primary(void) {
    const Token *t = &toks[pos++];
    Expr *e;
    switch (t->kind) {
    case T_INT:
        e = new_expr(E_INT, t->line);
        e->value = t->value;
        return e;
    case T_IDENT:
        e = new_expr(accept(O_LPAREN) ? E_CALL : E_VAR, t->line);
        e->name = (int)t->value;
        return e->kind == E_CALL ? parse_items(e, O_RPAREN) : e;
    case K_ARRAY:
    case K_LEN:
        e = new_expr(t->kind == K_ARRAY ? E_ARRAY : E_LEN, t->line);
        expect(O_LPAREN);
        e->a = parse_expr();
        expect(O_RPAREN);
        return e;
    case O_LPAREN:
        e = parse_expr();
        expect(O_RPAREN);
        return e;
    case O_LBRACKET:
        return parse_items(new_expr(E_LIST, t->line), O_RBRACKET);
    default:
        pos--;
        syntax_error();
    }
}

static Expr *parse_postfix(void) {
    Expr *e = parse_primary();
    while (peek() == O_LBRACKET) {
        int line = toks[pos++].line;
        Expr *index = parse_expr();
        expect(O_RBRACKET);
        e = new_binary(E_INDEX, 0, line, e, index);
    }
    return e;
}

static Expr *parse_unary(void) {
    int kind = peek();
    if (kind != O_MINUS && kind != O_NOT) return parse_postfix();
    int line = toks[pos++].line;
    return new_binary(kind == O_MINUS ? E_NEG : E_NOT, kind, line, parse_unary(), NULL);
}

static Expr *parse_product(void) {
    Expr *e = parse_unary();
    for (int op; (op = peek()) == O_STAR || op == O_SLASH || op == O_PERCENT;) {
        int line = toks[pos++].line;
        e = new_binary(E_BINARY, op, line, e, parse_unary());
    }
    return e;
}

static Expr *parse_sum(void) {
    Expr *e = parse_product();
    for (int op; (op = peek()) == O_PLUS || op == O_MINUS;) {
        int line = toks[pos++].line;
        e = new_binary(E_BINARY, op, line, e, parse_product());
    }
    return e;
}

/* Comparisons do not chain: at most one operator per level. */
static Expr *parse_relation(void) {
    Expr *e = parse_sum();
    int op = peek();
    if (op == O_LT || op == O_LE || op == O_GT || op == O_GE) {
        int line = toks[pos++].line;
        e = new_binary(E_BINARY, op, line, e, parse_sum());
    }
    return e;
}

static Expr *parse_equality(void) {
    Expr *e = parse_relation();
    int op = peek();
    if (op == O_EQ || op == O_NE) {
        int line = toks[pos++].line;
        e = new_binary(E_BINARY, op, line, e, parse_relation());
    }
    return e;
}

static Expr *parse_and(void) {
    Expr *e = parse_equality();
    while (peek() == O_AND) {
        int line = toks[pos++].line;
        e = new_binary(E_AND, O_AND, line, e, parse_equality());
    }
    return e;
}

static Expr *parse_expr(void) {
    Expr *e = parse_and();
    while (peek() == O_OR) {
        int line = toks[pos++].line;
        e = new_binary(E_OR, O_OR, line, e, parse_and());
    }
    return e;
}

static Stmt *parse_stmt(void);

/* Parses "{ statements }" without opening a scope. */
static Stmt *parse_block_body(void) {
    expect(O_LBRACE);
    Stmt *head = NULL, **tail = &head;
    while (!accept(O_RBRACE)) {
        *tail = parse_stmt();
        tail = &(*tail)->next;
    }
    return head;
}

static Stmt *parse_block(void) {
    int saved = open_scope();
    Stmt *body = parse_block_body();
    close_scope(saved);
    return body;
}

static Stmt *new_stmt(int kind, int line) {
    Stmt *s = xmalloc(sizeof *s);
    s->kind = kind;
    s->line = line;
    return s;
}

static Stmt *parse_if(void) {
    Stmt *s = new_stmt(S_IF, toks[pos++].line);
    expect(O_LPAREN);
    s->expr = parse_expr();
    expect(O_RPAREN);
    s->body = parse_block();
    if (accept(K_ELSE)) s->orelse = peek() == K_IF ? parse_if() : parse_block();
    return s;
}

static int is_target(const Expr *e) {
    while (e->kind == E_INDEX) e = e->a;
    return e->kind == E_VAR;
}

static Stmt *parse_stmt(void) {
    const Token *t = &toks[pos];
    Stmt *s;
    switch (t->kind) {
    case K_LET:
        pos++;
        s = new_stmt(S_LET, t->line);
        s->name = declare(expect_ident());
        expect(O_ASSIGN);
        s->expr = parse_expr();
        break;
    case K_PRINT:
        pos++;
        s = new_stmt(S_PRINT, t->line);
        s->expr = parse_expr();
        break;
    case K_IF:
        return parse_if();
    case K_WHILE:
        pos++;
        s = new_stmt(S_WHILE, t->line);
        expect(O_LPAREN);
        s->expr = parse_expr();
        expect(O_RPAREN);
        loop_depth++;
        s->body = parse_block();
        loop_depth--;
        return s;
    case K_BREAK:
    case K_CONTINUE:
        if (loop_depth == 0) syntax_error();
        pos++;
        s = new_stmt(t->kind == K_BREAK ? S_BREAK : S_CONTINUE, t->line);
        break;
    case K_RETURN:
        if (!in_function) syntax_error();
        pos++;
        s = new_stmt(S_RETURN, t->line);
        if (peek() != O_SEMI) s->expr = parse_expr();
        break;
    case O_LBRACE:
        s = new_stmt(S_BLOCK, t->line);
        s->body = parse_block();
        return s;
    default: {
        Expr *e = parse_expr();
        if (t->kind == T_IDENT && peek() == O_ASSIGN && is_target(e)) {
            pos++;
            s = new_stmt(S_ASSIGN, t->line);
            s->target = e;
            s->expr = parse_expr();
        } else {
            s = new_stmt(S_EXPR, t->line);
            s->expr = e;
        }
        break;
    }
    }
    expect(O_SEMI);
    return s;
}

static void parse_func(void) {
    pos++; /* fn */
    int at = expect_ident();
    Func *f = &funcs[toks[at].value];
    if (f->defined) {
        pos = at;
        syntax_error();
    }
    f->defined = 1;
    expect(O_LPAREN);
    int saved = open_scope(); /* the parameters belong to the body's scope */
    int cap = 0;
    if (!accept(O_RPAREN)) {
        do {
            int name = declare(expect_ident());
            if (f->nparams == cap) {
                cap = cap ? 2 * cap : 4;
                f->params = xrealloc(f->params, cap * sizeof *f->params);
            }
            f->params[f->nparams++] = name;
        } while (accept(O_COMMA));
        expect(O_RPAREN);
    }
    in_function = 1;
    f->body = parse_block_body();
    in_function = 0;
    close_scope(saved);
}

/* Parses the whole program into *program; returns the error line, or 0 if it is valid. */
static int parse_program(Stmt **program) {
    funcs = xmalloc((nnames + 1) * sizeof *funcs);
    declared = xmalloc((ntoks + 1) * sizeof *declared);
    if (setjmp(syntax_jmp)) return toks[pos].line;
    Stmt **tail = program;
    while (peek() != T_END) {
        if (peek() == K_FN) {
            parse_func();
        } else {
            *tail = parse_stmt();
            tail = &(*tail)->next;
        }
    }
    return 0;
}

/* ---------------- Runtime ---------------- */

typedef struct Array Array;
typedef struct {
    Array *arr; /* NULL for an integer */
    int64_t num;
} Value;

struct Array {
    int printing; /* set while print is inside this array */
    int64_t len;
    Value items[];
};

typedef struct {
    int name;
    Value value;
} Var;

enum { F_NORMAL, F_BREAK, F_CONTINUE, F_RETURN };

#define HIDDEN (-1) /* name of an argument slot before the call starts */

/* All variables of all active calls; the current call's start at frame_base. */
static Var *vars;
static int nvars, vars_cap, frame_base;
static int depth;
static Value return_value;

static jmp_buf runtime_jmp;
static int error_line;
static const char *error_kind;

static _Noreturn void runtime_error(int line, const char *kind) {
    error_line = line;
    error_kind = kind;
    longjmp(runtime_jmp, 1);
}

static Value integer(int64_t n) { return (Value){NULL, n}; }

static Value array_value(int64_t len) {
    Array *a = xmalloc(sizeof *a + (size_t)len * sizeof(Value));
    a->len = len;
    return (Value){a, 0};
}

static void push_var(int name, Value v) {
    if (nvars == vars_cap) {
        vars_cap = vars_cap ? 2 * vars_cap : 256;
        vars = xrealloc(vars, vars_cap * sizeof *vars);
    }
    vars[nvars++] = (Var){name, v};
}

/* Returns the slot of the variable named by an E_VAR in the current call. */
static int find_var(const Expr *e) {
    for (int i = nvars - 1; i >= frame_base; i--) {
        if (vars[i].name == e->name) return i;
    }
    runtime_error(e->line, "undefined variable");
}

static int64_t as_int(Value v, int line) {
    if (v.arr) runtime_error(line, "type error");
    return v.num;
}

static Value *element(Value arr, Value index, int line) {
    if (!arr.arr || index.arr) runtime_error(line, "type error");
    if (index.num < 0 || index.num >= arr.arr->len) runtime_error(line, "index out of range");
    return &arr.arr->items[index.num];
}

static int exec_list(Stmt *s);
static Value eval(const Expr *e);

static Value call(const Expr *e) {
    const Func *f = &funcs[e->name];
    if (!f->defined) runtime_error(e->line, "undefined function");
    if (f->nparams != e->count) runtime_error(e->line, "wrong argument count");
    int first = nvars;
    for (const Expr *arg = e->a; arg; arg = arg->next) {
        Value v = eval(arg);
        push_var(HIDDEN, v);
    }
    if (depth == MAX_CALLS) runtime_error(e->line, "stack overflow");
    for (int i = 0; i < f->nparams; i++) vars[first + i].name = f->params[i];
    int saved_base = frame_base;
    frame_base = first;
    depth++;
    Value result = integer(0);
    if (exec_list(f->body) == F_RETURN) result = return_value;
    depth--;
    frame_base = saved_base;
    nvars = first;
    return result;
}

static Value binary(const Expr *e) {
    Value a = eval(e->a), b = eval(e->b);
    if (e->op == O_EQ || e->op == O_NE) {
        if ((a.arr == NULL) != (b.arr == NULL)) runtime_error(e->line, "type error");
        int equal = a.arr ? a.arr == b.arr : a.num == b.num;
        return integer(e->op == O_EQ ? equal : !equal);
    }
    int64_t x = as_int(a, e->line), y = as_int(b, e->line), r = 0;
    switch (e->op) {
    case O_PLUS:
        if (__builtin_add_overflow(x, y, &r)) runtime_error(e->line, "overflow");
        break;
    case O_MINUS:
        if (__builtin_sub_overflow(x, y, &r)) runtime_error(e->line, "overflow");
        break;
    case O_STAR:
        if (__builtin_mul_overflow(x, y, &r)) runtime_error(e->line, "overflow");
        break;
    case O_SLASH:
        if (y == 0) runtime_error(e->line, "division by zero");
        if (x == INT64_MIN && y == -1) runtime_error(e->line, "overflow");
        r = x / y;
        break;
    case O_PERCENT:
        if (y == 0) runtime_error(e->line, "division by zero");
        r = y == -1 ? 0 : x % y; /* INT64_MIN % -1 is undefined in C */
        break;
    case O_LT: r = x < y; break;
    case O_LE: r = x <= y; break;
    case O_GT: r = x > y; break;
    case O_GE: r = x >= y; break;
    }
    return integer(r);
}

static Value eval(const Expr *e) {
    switch (e->kind) {
    case E_INT:
        return integer(e->value);
    case E_VAR:
        return vars[find_var(e)].value;
    case E_CALL:
        return call(e);
    case E_ARRAY: {
        int64_t n = as_int(eval(e->a), e->line);
        if (n < 0) runtime_error(e->line, "negative size");
        return array_value(n);
    }
    case E_LEN: {
        Value v = eval(e->a);
        if (!v.arr) runtime_error(e->line, "type error");
        return integer(v.arr->len);
    }
    case E_LIST: {
        Value list = array_value(e->count);
        int i = 0;
        for (const Expr *item = e->a; item; item = item->next) {
            Value v = eval(item);
            list.arr->items[i++] = v;
        }
        return list;
    }
    case E_INDEX: {
        Value arr = eval(e->a);
        Value index = eval(e->b);
        return *element(arr, index, e->line);
    }
    case E_NEG: {
        int64_t x = as_int(eval(e->a), e->line);
        if (x == INT64_MIN) runtime_error(e->line, "overflow");
        return integer(-x);
    }
    case E_NOT:
        return integer(as_int(eval(e->a), e->line) == 0);
    case E_AND:
        if (as_int(eval(e->a), e->line) == 0) return integer(0);
        return integer(as_int(eval(e->b), e->line) != 0);
    case E_OR:
        if (as_int(eval(e->a), e->line) != 0) return integer(1);
        return integer(as_int(eval(e->b), e->line) != 0);
    case E_BINARY:
        return binary(e);
    }
    return integer(0);
}

static void print_value(Value v) {
    if (!v.arr) {
        printf("%" PRId64, v.num);
        return;
    }
    Array *a = v.arr;
    a->printing = 1;
    putchar('[');
    for (int64_t i = 0; i < a->len; i++) {
        if (i > 0) fputs(", ", stdout);
        if (a->items[i].arr && a->items[i].arr->printing) fputs("[...]", stdout);
        else print_value(a->items[i]);
    }
    putchar(']');
    a->printing = 0;
}

/* Runs a block in a fresh scope: its variables vanish when it ends. */
static int exec_block(Stmt *s) {
    int mark = nvars;
    int flow = exec_list(s);
    nvars = mark;
    return flow;
}

static int exec(const Stmt *s) {
    switch (s->kind) {
    case S_LET: {
        Value v = eval(s->expr);
        push_var(s->name, v);
        return F_NORMAL;
    }
    case S_ASSIGN: {
        const Expr *t = s->target;
        if (t->kind == E_VAR) {
            int slot = find_var(t);
            Value v = eval(s->expr);
            vars[slot].value = v;
        } else {
            /* Evaluating t->a finds the variable and applies all indexes but the last. */
            Value arr = eval(t->a);
            Value index = eval(t->b);
            Value v = eval(s->expr);
            *element(arr, index, t->line) = v;
        }
        return F_NORMAL;
    }
    case S_EXPR:
        eval(s->expr);
        return F_NORMAL;
    case S_PRINT:
        print_value(eval(s->expr));
        putchar('\n');
        return F_NORMAL;
    case S_IF:
        if (as_int(eval(s->expr), s->line) != 0) return exec_block(s->body);
        return exec_block(s->orelse);
    case S_WHILE:
        while (as_int(eval(s->expr), s->line) != 0) {
            int flow = exec_block(s->body);
            if (flow == F_BREAK) break;
            if (flow == F_RETURN) return flow;
        }
        return F_NORMAL;
    case S_BREAK:
        return F_BREAK;
    case S_CONTINUE:
        return F_CONTINUE;
    case S_RETURN:
        return_value = s->expr ? eval(s->expr) : integer(0);
        return F_RETURN;
    case S_BLOCK:
        return exec_block(s->body);
    }
    return F_NORMAL;
}

static int exec_list(Stmt *s) {
    for (; s; s = s->next) {
        int flow = exec(s);
        if (flow != F_NORMAL) return flow;
    }
    return F_NORMAL;
}

static char *source;
static size_t source_len;

static void *run(void *arg) {
    (void)arg;
    lex(source, source_len);
    Stmt *program = NULL;
    int line = parse_program(&program);
    if (line) {
        printf("SYNTAX ERROR line %d\n", line);
        return NULL;
    }
    if (setjmp(runtime_jmp)) {
        printf("RUNTIME ERROR line %d: %s\n", error_line, error_kind);
        return NULL;
    }
    exec_list(program);
    return NULL;
}

int main(void) {
    source = read_all(&source_len);
    static char out_buf[1 << 16];
    setvbuf(stdout, out_buf, _IOFBF, sizeof out_buf);

    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, STACK_SIZE);
    pthread_t thread;
    if (pthread_create(&thread, &attr, run, NULL) != 0) {
        fputs("cannot create thread\n", stderr);
        return 1;
    }
    pthread_join(thread, NULL);
    fflush(stdout);
    return 0;
}
