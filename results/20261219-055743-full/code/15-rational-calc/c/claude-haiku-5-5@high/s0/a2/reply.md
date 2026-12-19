```c
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { int neg; size_t n; uint32_t *d; } Big;
typedef struct { Big n, d; } Rat;

enum { N_NUM, N_VAR, N_NEG, N_ADD, N_SUB, N_MUL, N_DIV, N_POW,
       N_FLOOR, N_CEIL, N_ROUND, N_ABS, N_NUMF, N_DENF };
enum { T_NUM, T_NAME, T_FUNC, T_OP, T_END };

typedef struct Node {
    int t;
    struct Node *l, *r;
    Rat val;
    char *name;
} Node;

typedef struct {
    int t;
    int op;
    int hasdot;
    char *name;
    Rat val;
} Tok;

typedef struct { char *name; Rat val; } Var;

static char errmsg[1200];
static Var *vars = NULL;
static size_t nvars = 0, capvars = 0;
static Tok *T = NULL;
static size_t P = 0;

static void die(void) { fputs("out of memory\n", stderr); exit(1); }
static void *xmalloc(size_t n) { void *p = malloc(n ? n : 1); if (!p) die(); return p; }
static void *xcalloc(size_t n, size_t s) { void *p = calloc(n ? n : 1, s ? s : 1); if (!p) die(); return p; }
static char *xstrn(const char *s, size_t n) { char *r = xmalloc(n + 1); memcpy(r, s, n); r[n] = 0; return r; }

/* ---------- big integers (sign-magnitude, 32-bit limbs) ---------- */

static void big_free(Big *b) { free(b->d); b->d = NULL; b->n = 0; b->neg = 0; }
static Big big_new(size_t n) { Big b; b.neg = 0; b.n = n; b.d = xcalloc(n, sizeof(uint32_t)); return b; }
static void big_norm(Big *b) {
    while (b->n && b->d[b->n - 1] == 0) b->n--;
    if (!b->n) b->neg = 0;
}
static Big big_copy(const Big *a) {
    Big b = big_new(a->n);
    if (a->n) memcpy(b.d, a->d, a->n * sizeof(uint32_t));
    b.neg = a->neg;
    big_norm(&b);
    return b;
}
static Big big_from_u64(uint64_t v) {
    Big b = big_new(2);
    b.d[0] = (uint32_t)v;
    b.d[1] = (uint32_t)(v >> 32);
    big_norm(&b);
    return b;
}
static int mag_cmp(const Big *a, const Big *b) {
    if (a->n != b->n) return a->n < b->n ? -1 : 1;
    for (size_t i = a->n; i-- > 0;)
        if (a->d[i] != b->d[i]) return a->d[i] < b->d[i] ? -1 : 1;
    return 0;
}
static Big mag_add(const Big *a, const Big *b) {
    size_t n = (a->n > b->n ? a->n : b->n) + 1;
    Big r = big_new(n);
    uint64_t c = 0;
    for (size_t i = 0; i < n; i++) {
        uint64_t s = c;
        if (i < a->n) s += a->d[i];
        if (i < b->n) s += b->d[i];
        r.d[i] = (uint32_t)s;
        c = s >> 32;
    }
    big_norm(&r);
    return r;
}
/* requires |a| >= |b| */
static Big mag_sub(const Big *a, const Big *b) {
    Big r = big_new(a->n);
    int64_t br = 0;
    for (size_t i = 0; i < a->n; i++) {
        int64_t t = (int64_t)a->d[i] - br - (i < b->n ? (int64_t)b->d[i] : 0);
        if (t < 0) { t += (int64_t)1 << 32; br = 1; }
        else br = 0;
        r.d[i] = (uint32_t)t;
    }
    big_norm(&r);
    return r;
}
static Big mag_mul(const Big *a, const Big *b) {
    if (!a->n || !b->n) return big_new(0);
    Big r = big_new(a->n + b->n);
    for (size_t i = 0; i < a->n; i++) {
        uint64_t c = 0;
        uint64_t ai = a->d[i];
        for (size_t j = 0; j < b->n; j++) {
            uint64_t t = ai * b->d[j] + r.d[i + j] + c;
            r.d[i + j] = (uint32_t)t;
            c = t >> 32;
        }
        r.d[i + b->n] = (uint32_t)c;
    }
    big_norm(&r);
    return r;
}
static Big mag_divsmall(const Big *a, uint32_t m, uint32_t *rem) {
    Big q = big_new(a->n);
    uint64_t r = 0;
    for (size_t i = a->n; i-- > 0;) {
        uint64_t cur = (r << 32) | a->d[i];
        q.d[i] = (uint32_t)(cur / m);
        r = cur % m;
    }
    if (rem) *rem = (uint32_t)r;
    big_norm(&q);
    return q;
}
/* Knuth algorithm D on magnitudes; b nonzero. */
static void mag_divmod(const Big *a, const Big *b, Big *q, Big *r) {
    if (mag_cmp(a, b) < 0) {
        *q = big_new(0);
        *r = big_copy(a);
        r->neg = 0;
        return;
    }
    if (b->n == 1) {
        uint32_t rem = 0;
        *q = mag_divsmall(a, b->d[0], &rem);
        *r = big_from_u64(rem);
        return;
    }
    size_t na = a->n, nb = b->n;
    int s = __builtin_clz(b->d[nb - 1]);
    uint32_t *vn = xcalloc(nb, sizeof(uint32_t));
    uint32_t *un = xcalloc(na + 1, sizeof(uint32_t));
    for (size_t i = nb - 1; i > 0; i--)
        vn[i] = (uint32_t)((b->d[i] << s) | (uint32_t)((uint64_t)b->d[i - 1] >> (32 - s)));
    vn[0] = b->d[0] << s;
    un[na] = (uint32_t)((uint64_t)a->d[na - 1] >> (32 - s));
    for (size_t i = na - 1; i > 0; i--)
        un[i] = (uint32_t)((a->d[i] << s) | (uint32_t)((uint64_t)a->d[i - 1] >> (32 - s)));
    un[0] = a->d[0] << s;

    size_t qn = na - nb + 1;
    uint32_t *qd = xcalloc(qn, sizeof(uint32_t));
    const uint64_t B = (uint64_t)1 << 32;
    for (size_t j = qn; j-- > 0;) {
        uint64_t num2 = ((uint64_t)un[j + nb] << 32) | un[j + nb - 1];
        uint64_t qhat = num2 / vn[nb - 1];
        uint64_t rhat = num2 % vn[nb - 1];
        while (qhat >= B || qhat * vn[nb - 2] > ((rhat << 32) | un[j + nb - 2])) {
            qhat--;
            rhat += vn[nb - 1];
            if (rhat >= B) break;
        }
        int64_t k = 0, t;
        for (size_t i = 0; i < nb; i++) {
            uint64_t p = qhat * vn[i];
            t = (int64_t)un[i + j] - k - (int64_t)(p & 0xFFFFFFFFu);
            un[i + j] = (uint32_t)t;
            k = (int64_t)(p >> 32) - (t >> 32);
        }
        t = (int64_t)un[j + nb] - k;
        un[j + nb] = (uint32_t)t;
        qd[j] = (uint32_t)qhat;
        if (t < 0) {
            qd[j]--;
            k = 0;
            for (size_t i = 0; i < nb; i++) {
                uint64_t s2 = (uint64_t)un[i + j] + vn[i] + (uint64_t)k;
                un[i + j] = (uint32_t)s2;
                k = (int64_t)(s2 >> 32);
            }
            un[j + nb] += (uint32_t)k;
        }
    }
    Big rr = big_new(nb);
    for (size_t i = 0; i < nb; i++) {
        uint32_t lo = un[i] >> s;
        uint32_t hi = (i + 1 < nb) ? (uint32_t)(((uint64_t)un[i + 1]) << (32 - s)) : 0;
        rr.d[i] = lo | hi;
    }
    free(vn);
    free(un);
    Big qq;
    qq.neg = 0; qq.n = qn; qq.d = qd;
    big_norm(&qq);
    *q = qq;
    big_norm(&rr);
    *r = rr;
}
/* quotient of magnitudes, sign taken from a; remainder ignored (exact use) */
static Big div_q(const Big *a, const Big *b) {
    Big q, r;
    mag_divmod(a, b, &q, &r);
    big_free(&r);
    q.neg = a->neg;
    big_norm(&q);
    return q;
}
static Big big_muladd_small(const Big *a, uint32_t m, uint32_t add) {
    Big r = big_new(a->n + 1);
    uint64_t c = add;
    for (size_t i = 0; i < a->n; i++) {
        uint64_t t = (uint64_t)a->d[i] * m + c;
        r.d[i] = (uint32_t)t;
        c = t >> 32;
    }
    r.d[a->n] = (uint32_t)c;
    big_norm(&r);
    return r;
}
static Big big_pow10(unsigned k) {
    Big r = big_from_u64(1);
    for (unsigned i = 0; i < k; i++) {
        Big t = big_muladd_small(&r, 10, 0);
        big_free(&r);
        r = t;
    }
    return r;
}
/* a + (negb ? -b : b) */
static Big big_addsub(const Big *a, const Big *b, int negb) {
    int bneg = (b->n ? b->neg : 0) ^ negb;
    Big r;
    if (a->n == 0) { r = big_copy(b); r.neg = bneg; big_norm(&r); return r; }
    if (b->n == 0) return big_copy(a);
    if (a->neg == bneg) { r = mag_add(a, b); r.neg = a->neg; }
    else if (mag_cmp(a, b) >= 0) { r = mag_sub(a, b); r.neg = a->neg; }
    else { r = mag_sub(b, a); r.neg = bneg; }
    big_norm(&r);
    return r;
}
static Big big_mul(const Big *a, const Big *b) {
    Big r = mag_mul(a, b);
    r.neg = a->neg ^ b->neg;
    big_norm(&r);
    return r;
}
static Big mag_gcd(const Big *a, const Big *b) {
    Big x = big_copy(a); x.neg = 0;
    Big y = big_copy(b); y.neg = 0;
    while (y.n) {
        Big q, r;
        mag_divmod(&x, &y, &q, &r);
        big_free(&q);
        big_free(&x);
        x = y;
        y = r;
    }
    big_free(&y);
    return x;
}
static char *big_to_str(const Big *a) {
    if (a->n == 0) { char *s = xmalloc(2); s[0] = '0'; s[1] = 0; return s; }
    Big t = big_copy(a); t.neg = 0;
    size_t cap = 2 * a->n + 2;
    uint32_t *ch = xmalloc(cap * sizeof(uint32_t));
    size_t nc = 0;
    while (t.n) {
        uint32_t rem = 0;
        Big q = mag_divsmall(&t, 1000000000u, &rem);
        big_free(&t);
        t = q;
        ch[nc++] = rem;
    }
    big_free(&t);
    uint32_t top = ch[nc - 1];
    size_t td = 1;
    while (top >= 10) { top /= 10; td++; }
    size_t len = 9 * (nc - 1) + td;
    char *s = xmalloc(len + 1);
    size_t pos = len;
    for (size_t i = 0; i < nc; i++) {
        uint32_t x = ch[i];
        size_t cnt = (i == nc - 1) ? td : 9;
        for (size_t k = 0; k < cnt; k++) {
            s[--pos] = (char)('0' + x % 10);
            x /= 10;
        }
    }
    s[len] = 0;
    free(ch);
    return s;
}
static Big big_pow_mag(const Big *b, unsigned e) {
    Big r = big_from_u64(1);
    for (unsigned i = 0; i < e; i++) {
        Big t = mag_mul(&r, b);
        big_free(&r);
        r = t;
    }
    return r;
}

/* ---------- rationals ---------- */

static void rat_free(Rat *r) { big_free(&r->n); big_free(&r->d); }
static Rat rat_copy(const Rat *a) { Rat r; r.n = big_copy(&a->n); r.d = big_copy(&a->d); return r; }
static int rat_is_int(const Rat *a) { return a->d.n == 1 && a->d.d[0] == 1; }
static Rat rat_int_big(Big n) { Rat r; r.n = n; r.d = big_from_u64(1); return r; }

static void rat_reduce(Rat *r) {
    if (r->n.n == 0) {
        big_free(&r->d);
        r->d = big_from_u64(1);
        r->n.neg = 0;
        return;
    }
    if (rat_is_int(r)) return;
    Big g = mag_gcd(&r->n, &r->d);
    if (!(g.n == 1 && g.d[0] == 1)) {
        Big nn = div_q(&r->n, &g);
        Big dd = div_q(&r->d, &g);
        big_free(&r->n);
        big_free(&r->d);
        r->n = nn;
        r->d = dd;
    }
    big_free(&g);
}

static Rat rat_from_digits(const char *ip, size_t ni, const char *fp, size_t nf) {
    Big num = big_new(0);
    for (size_t i = 0; i < ni + nf; i++) {
        char c = i < ni ? ip[i] : fp[i - ni];
        Big t = big_muladd_small(&num, 10, (uint32_t)(c - '0'));
        big_free(&num);
        num = t;
    }
    Rat r;
    r.n = num;
    r.d = big_pow10((unsigned)nf);
    rat_reduce(&r);
    return r;
}

static Rat rat_addsub(const Rat *a, const Rat *b, int negb) {
    Rat r;
    Big bn = big_copy(&b->n);
    if (negb && bn.n) bn.neg ^= 1;
    Big g = mag_gcd(&a->d, &b->d);
    if (g.n == 1 && g.d[0] == 1) {
        Big t1 = big_mul(&a->n, &b->d);
        Big t2 = big_mul(&bn, &a->d);
        r.n = big_addsub(&t1, &t2, 0);
        r.d = mag_mul(&a->d, &b->d);
        big_free(&t1);
        big_free(&t2);
    } else {
        Big bd1 = div_q(&b->d, &g);
        Big ad1 = div_q(&a->d, &g);
        Big t1 = big_mul(&a->n, &bd1);
        Big t2 = big_mul(&bn, &ad1);
        Big t = big_addsub(&t1, &t2, 0);
        big_free(&t1);
        big_free(&t2);
        Big d2 = mag_gcd(&t, &g);
        r.n = div_q(&t, &d2);
        Big bdq = div_q(&b->d, &d2);
        r.d = mag_mul(&ad1, &bdq);
        big_free(&t);
        big_free(&d2);
        big_free(&bdq);
        big_free(&bd1);
        big_free(&ad1);
    }
    big_free(&g);
    big_free(&bn);
    if (r.n.n == 0) {
        big_free(&r.d);
        r.d = big_from_u64(1);
    }
    return r;
}

static Rat rat_mul(const Rat *a, const Rat *b) {
    Rat r;
    if (a->n.n == 0 || b->n.n == 0) {
        r.n = big_new(0);
        r.d = big_from_u64(1);
        return r;
    }
    Big g1 = mag_gcd(&a->n, &b->d);
    Big g2 = mag_gcd(&b->n, &a->d);
    Big an = div_q(&a->n, &g1);
    Big bd = div_q(&b->d, &g1);
    Big bn = div_q(&b->n, &g2);
    Big ad = div_q(&a->d, &g2);
    r.n = big_mul(&an, &bn);
    r.d = mag_mul(&ad, &bd);
    big_free(&an); big_free(&bd); big_free(&bn); big_free(&ad);
    big_free(&g1); big_free(&g2);
    return r;
}

static Rat rat_div(const Rat *a, const Rat *b) {
    Rat inv;
    inv.n = big_copy(&b->d);
    inv.n.neg = b->n.neg;
    big_norm(&inv.n);
    inv.d = big_copy(&b->n);
    inv.d.neg = 0;
    big_norm(&inv.d);
    Rat r = rat_mul(a, &inv);
    rat_free(&inv);
    return r;
}

static Rat rat_neg(const Rat *a) {
    Rat r = rat_copy(a);
    if (r.n.n) r.n.neg ^= 1;
    return r;
}

static Big int_floor(const Rat *a) {
    Big q, r;
    mag_divmod(&a->n, &a->d, &q, &r);
    if (a->n.neg) {
        if (r.n) {
            Big one = big_from_u64(1);
            Big t = mag_add(&q, &one);
            big_free(&q); big_free(&one);
            q = t;
        }
        q.neg = 1;
    }
    big_free(&r);
    big_norm(&q);
    return q;
}

static Big int_ceil(const Rat *a) {
    Big q, r;
    mag_divmod(&a->n, &a->d, &q, &r);
    if (a->n.neg) {
        q.neg = 1;
    } else if (r.n) {
        Big one = big_from_u64(1);
        Big t = mag_add(&q, &one);
        big_free(&q); big_free(&one);
        q = t;
    }
    big_free(&r);
    big_norm(&q);
    return q;
}

static Big int_round(const Rat *a) {
    Big m2 = mag_add(&a->n, &a->n);
    Big num = mag_add(&m2, &a->d);
    Big den = mag_add(&a->d, &a->d);
    Big q, r;
    mag_divmod(&num, &den, &q, &r);
    big_free(&r);
    big_free(&num);
    big_free(&den);
    big_free(&m2);
    q.neg = a->n.neg;
    big_norm(&q);
    return q;
}

/* ---------- output ---------- */

static void print_digits(const Big *a) {
    char *s = big_to_str(a);
    fputs(s, stdout);
    free(s);
}

static void print_rat(const Rat *r) {
    if (r->n.n && r->n.neg) putchar('-');
    print_digits(&r->n);
    if (!rat_is_int(r)) {
        putchar('/');
        print_digits(&r->d);
    }
    putchar('\n');
}

static void print_places(const Rat *a, unsigned K) {
    Big p10 = big_pow10(K);
    Big m = mag_mul(&a->n, &p10);
    Big m2 = mag_add(&m, &m);
    Big num = mag_add(&m2, &a->d);
    Big den = mag_add(&a->d, &a->d);
    Big q, r;
    mag_divmod(&num, &den, &q, &r);
    big_free(&r);
    big_free(&num);
    big_free(&den);
    big_free(&m2);
    big_free(&m);
    big_free(&p10);
    char *s = big_to_str(&q);
    size_t len = strlen(s);
    if (a->n.n && a->n.neg && q.n) putchar('-');
    if (K == 0) {
        fputs(s, stdout);
    } else if (len <= K) {
        fputs("0.", stdout);
        for (size_t i = 0; i < K - len; i++) putchar('0');
        fputs(s, stdout);
    } else {
        fwrite(s, 1, len - K, stdout);
        putchar('.');
        fwrite(s + len - K, 1, K, stdout);
    }
    putchar('\n');
    free(s);
    big_free(&q);
}

/* ---------- tokenizer ---------- */

static int is_digit(char c) { return c >= '0' && c <= '9'; }
static int is_alpha(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }

static int func_code(const char *s, size_t n) {
    static const struct { const char *s; int code; } tab[] = {
        {"floor", N_FLOOR}, {"ceil", N_CEIL}, {"round", N_ROUND},
        {"abs", N_ABS}, {"num", N_NUMF}, {"den", N_DENF}};
    for (size_t i = 0; i < sizeof tab / sizeof tab[0]; i++)
        if (strlen(tab[i].s) == n && memcmp(tab[i].s, s, n) == 0) return tab[i].code;
    return -1;
}

static void free_toks(Tok *tk, size_t n) {
    for (size_t i = 0; i < n; i++) {
        free(tk[i].name);
        rat_free(&tk[i].val);
    }
    free(tk);
}

static int tokenize(const char *s, size_t len, Tok **out, size_t *nout) {
    Tok *tk = xcalloc(len + 2, sizeof(Tok));
    size_t n = 0, i = 0;
    while (i < len) {
        char c = s[i];
        if (c == ' ' || c == '\t') { i++; continue; }
        if (is_digit(c)) {
            size_t st = i;
            while (i < len && is_digit(s[i])) i++;
            size_t ie = i, fs = i, fe = i;
            int hasdot = 0;
            if (i + 1 < len && s[i] == '.' && is_digit(s[i + 1])) {
                hasdot = 1;
                i++;
                fs = i;
                while (i < len && is_digit(s[i])) i++;
                fe = i;
            }
            Tok *t = &tk[n++];
            t->t = T_NUM;
            t->hasdot = hasdot;
            t->val = rat_from_digits(s + st, ie - st, s + fs, fe - fs);
        } else if (is_alpha(c)) {
            size_t st = i;
            while (i < len && (is_alpha(s[i]) || is_digit(s[i]))) i++;
            size_t L = i - st;
            Tok *t = &tk[n++];
            int code = func_code(s + st, L);
            if (code >= 0) {
                t->t = T_FUNC;
                t->op = code;
            } else {
                t->t = T_NAME;
                t->name = xstrn(s + st, L);
            }
        } else if (c != 0 && strchr("+-*/^()=:", c)) {
            Tok *t = &tk[n++];
            t->t = T_OP;
            t->op = c;
            i++;
        } else {
            free_toks(tk, n);
            return -1;
        }
    }
    tk[n].t = T_END;
    *out = tk;
    *nout = n;
    return 0;
}

/* ---------- parser ---------- */

static Node *node_new(int t) { Node *n = xcalloc(1, sizeof *n); n->t = t; return n; }
static void node_free(Node *n) {
    if (!n) return;
    node_free(n->l);
    node_free(n->r);
    rat_free(&n->val);
    free(n->name);
    free(n);
}
static int is_op(const Tok *t, char c) { return t->t == T_OP && t->op == c; }

static Node *parse_expr(void);

static Node *parse_atom(void) {
    Tok *t = &T[P];
    if (t->t == T_NUM) {
        P++;
        Node *n = node_new(N_NUM);
        n->val = rat_copy(&t->val);
        return n;
    }
    if (t->t == T_NAME) {
        P++;
        Node *n = node_new(N_VAR);
        n->name = xstrn(t->name, strlen(t->name));
        return n;
    }
    if (t->t == T_FUNC) {
        int code = t->op;
        P++;
        if (!is_op(&T[P], '(')) return NULL;
        P++;
        Node *e = parse_expr();
        if (!e) return NULL;
        if (!is_op(&T[P], ')')) { node_free(e); return NULL; }
        P++;
        Node *n = node_new(code);
        n->l = e;
        return n;
    }
    if (is_op(t, '(')) {
        P++;
        Node *e = parse_expr();
        if (!e) return NULL;
        if (!is_op(&T[P], ')')) { node_free(e); return NULL; }
        P++;
        return e;
    }
    return NULL;
}

static Node *parse_factor(void);

static Node *parse_power(void) {
    Node *a = parse_atom();
    if (!a) return NULL;
    if (is_op(&T[P], '^')) {
        P++;
        Node *b = parse_factor();
        if (!b) { node_free(a); return NULL; }
        Node *n = node_new(N_POW);
        n->l = a;
        n->r = b;
        return n;
    }
    return a;
}

static Node *parse_factor(void) {
    if (is_op(&T[P], '-')) {
        P++;
        Node *c = parse_factor();
        if (!c) return NULL;
        Node *n = node_new(N_NEG);
        n->l = c;
        return n;
    }
    return parse_power();
}

static Node *parse_term(void) {
    Node *l = parse_factor();
    if (!l) return NULL;
    while (is_op(&T[P], '*') || is_op(&T[P], '/')) {
        int isdiv = is_op(&T[P], '/');
        P++;
        Node *r = parse_factor();
        if (!r) { node_free(l); return NULL; }
        Node *n = node_new(isdiv ? N_DIV : N_MUL);
        n->l = l;
        n->r = r;
        l = n;
    }
    return l;
}

static Node *parse_expr(void) {
    Node *l = parse_term();
    if (!l) return NULL;
    while (is_op(&T[P], '+') || is_op(&T[P], '-')) {
        int issub = is_op(&T[P], '-');
        P++;
        Node *r = parse_term();
        if (!r) { node_free(l); return NULL; }
        Node *n = node_new(issub ? N_SUB : N_ADD);
        n->l = l;
        n->r = r;
        l = n;
    }
    return l;
}

/* ---------- variables and evaluation ---------- */

static Var *find_var(const char *name) {
    for (size_t i = 0; i < nvars; i++)
        if (strcmp(vars[i].name, name) == 0) return &vars[i];
    return NULL;
}

static void set_var(const char *name, Rat *v) {
    Var *x = find_var(name);
    if (x) {
        rat_free(&x->val);
        x->val = *v;
        return;
    }
    if (nvars == capvars) {
        capvars = capvars ? 2 * capvars : 16;
        vars = realloc(vars, capvars * sizeof(Var));
        if (!vars) die();
    }
    vars[nvars].name = xstrn(name, strlen(name));
    vars[nvars].val = *v;
    nvars++;
}

static int eval(const Node *nd, Rat *out) {
    switch (nd->t) {
    case N_NUM:
        *out = rat_copy(&nd->val);
        return 0;
    case N_VAR: {
        Var *v = find_var(nd->name);
        if (!v) {
            snprintf(errmsg, sizeof errmsg, "undefined variable %s", nd->name);
            return 1;
        }
        *out = rat_copy(&v->val);
        return 0;
    }
    case N_NEG: {
        Rat c;
        if (eval(nd->l, &c)) return 1;
        *out = rat_neg(&c);
        rat_free(&c);
        return 0;
    }
    case N_ADD:
    case N_SUB:
    case N_MUL:
    case N_DIV: {
        Rat a, b;
        if (eval(nd->l, &a)) return 1;
        if (eval(nd->r, &b)) { rat_free(&a); return 1; }
        if (nd->t == N_DIV && b.n.n == 0) {
            rat_free(&a); rat_free(&b);
            strcpy(errmsg, "division by zero");
            return 1;
        }
        switch (nd->t) {
        case N_ADD: *out = rat_addsub(&a, &b, 0); break;
        case N_SUB: *out = rat_addsub(&a, &b, 1); break;
        case N_MUL: *out = rat_mul(&a, &b); break;
        default:    *out = rat_div(&a, &b); break;
        }
        rat_free(&a);
        rat_free(&b);
        return 0;
    }
    case N_POW: {
        Rat A, B;
        if (eval(nd->l, &A)) return 1;
        if (eval(nd->r, &B)) { rat_free(&A); return 1; }
        int err = 0;
        long k = 0;
        if (!rat_is_int(&B)) {
            strcpy(errmsg, "non-integer exponent");
            err = 1;
        } else if (B.n.n > 1 || (B.n.n == 1 && B.n.d[0] > 1000)) {
            strcpy(errmsg, "exponent too large");
            err = 1;
        } else {
            k = B.n.n ? (long)B.n.d[0] : 0;
            if (B.n.neg) k = -k;
            if (k < 0 && A.n.n == 0) {
                strcpy(errmsg, "division by zero");
                err = 1;
            }
        }
        if (!err) {
            unsigned e = k < 0 ? (unsigned)(-k) : (unsigned)k;
            if (e == 0) {
                *out = rat_int_big(big_from_u64(1));
            } else {
                Big Pm = big_pow_mag(&A.n, e);
                Big Qm = big_pow_mag(&A.d, e);
                Pm.neg = (A.n.neg && (e & 1)) ? 1 : 0;
                big_norm(&Pm);
                if (k > 0) {
                    out->n = Pm;
                    out->d = Qm;
                } else {
                    out->n = Qm;
                    out->n.neg = Pm.neg;
                    big_norm(&out->n);
                    out->d = Pm;
                    out->d.neg = 0;
                    big_norm(&out->d);
                }
            }
        }
        rat_free(&A);
        rat_free(&B);
        return err;
    }
    default: {
        Rat c;
        if (eval(nd->l, &c)) return 1;
        switch (nd->t) {
        case N_FLOOR: *out = rat_int_big(int_floor(&c)); break;
        case N_CEIL:  *out = rat_int_big(int_ceil(&c)); break;
        case N_ROUND: *out = rat_int_big(int_round(&c)); break;
        case N_ABS: {
            out->n = big_copy(&c.n);
            out->n.neg = 0;
            out->d = big_copy(&c.d);
            break;
        }
        case N_NUMF: *out = rat_int_big(big_copy(&c.n)); break;
        case N_DENF: *out = rat_int_big(big_copy(&c.d)); break;
        default: break;
        }
        rat_free(&c);
        return 0;
    }
    }
}

/* ---------- driver ---------- */

static void process_line(const char *s, size_t len) {
    Tok *tk = NULL;
    size_t nt = 0;
    if (tokenize(s, len, &tk, &nt) != 0) {
        puts("ERROR syntax");
        return;
    }
    if (nt == 0) {
        free_toks(tk, nt);
        return;
    }
    T = tk;
    P = 0;
    int kind = 0;
    char *aname = NULL;
    if (T[0].t == T_NAME && is_op(&T[1], '=')) {
        kind = 1;
        aname = T[0].name;
        P = 2;
    }
    Node *e = parse_expr();
    int ok = e != NULL;
    int has_places = 0;
    unsigned places = 0;
    if (ok && kind == 0 && is_op(&T[P], ':')) {
        P++;
        if (T[P].t == T_NUM && !T[P].hasdot && rat_is_int(&T[P].val) &&
            (T[P].val.n.n == 0 || (T[P].val.n.n == 1 && T[P].val.n.d[0] <= 100))) {
            has_places = 1;
            places = T[P].val.n.n ? (unsigned)T[P].val.n.d[0] : 0;
            P++;
        } else {
            ok = 0;
        }
    }
    if (ok && T[P].t != T_END) ok = 0;
    if (!ok) {
        puts("ERROR syntax");
        node_free(e);
        free_toks(tk, nt);
        return;
    }
    Rat v;
    memset(&v, 0, sizeof v);
    if (eval(e, &v)) {
        printf("ERROR %s\n", errmsg);
    } else if (kind == 1) {
        print_rat(&v);
        set_var(aname, &v);
    } else if (has_places) {
        print_places(&v, places);
        rat_free(&v);
    } else {
        print_rat(&v);
        rat_free(&v);
    }
    node_free(e);
    free_toks(tk, nt);
    T = NULL;
}

int main(void) {
    size_t cap = 1024, len = 0;
    char *buf = xmalloc(cap);
    for (;;) {
        len = 0;
        int eof = 0;
        for (;;) {
            int c = getchar();
            if (c == EOF) { eof = 1; break; }
            if (c == '\n') break;
            if (len + 1 >= cap) {
                cap *= 2;
                buf = realloc(buf, cap);
                if (!buf) die();
            }
            buf[len++] = (char)c;
        }
        if (eof && len == 0) break;
        if (len && buf[len - 1] == '\r') len--;
        process_line(buf, len);
        if (eof) break;
    }
    free(buf);
    return 0;
}
```