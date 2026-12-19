/* Exact rational calculator (C17, standard library only). */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t i64;
typedef unsigned __int128 u128;
typedef __int128 i128;

static void *xmalloc(size_t bytes) {
    void *p = malloc(bytes ? bytes : 1);
    if (!p) {
        fputs("out of memory\n", stderr);
        exit(1);
    }
    return p;
}

/* ---------------------------------------------------------------- magnitudes */

/* Little-endian base-2^32 limbs without leading zero limbs; zero has n == 0.
 * Every Mag owns its buffer. */
typedef struct {
    u32 *d;
    size_t n;
} Mag;

static Mag mag_new(size_t n) {
    Mag m = {xmalloc(n * sizeof(u32)), n};
    return m;
}

static void mag_free(Mag *m) {
    free(m->d);
    m->d = NULL;
    m->n = 0;
}

static void mag_trim(Mag *m) {
    while (m->n && m->d[m->n - 1] == 0) m->n--;
}

static Mag mag_copy(Mag a) {
    Mag r = mag_new(a.n);
    if (a.n) memcpy(r.d, a.d, a.n * sizeof(u32));
    return r;
}

static Mag mag_from_u64(u64 x) {
    Mag r = mag_new(2);
    r.d[0] = (u32)x;
    r.d[1] = (u32)(x >> 32);
    mag_trim(&r);
    return r;
}

static int mag_is_one(Mag a) { return a.n == 1 && a.d[0] == 1; }

static int mag_cmp(Mag a, Mag b) {
    if (a.n != b.n) return a.n < b.n ? -1 : 1;
    for (size_t i = a.n; i-- > 0;)
        if (a.d[i] != b.d[i]) return a.d[i] < b.d[i] ? -1 : 1;
    return 0;
}

static Mag mag_add(Mag a, Mag b) {
    if (a.n < b.n) {
        Mag t = a;
        a = b;
        b = t;
    }
    Mag r = mag_new(a.n + 1);
    u64 c = 0;
    for (size_t i = 0; i < a.n; i++) {
        c += (u64)a.d[i] + (i < b.n ? b.d[i] : 0);
        r.d[i] = (u32)c;
        c >>= 32;
    }
    r.d[a.n] = (u32)c;
    mag_trim(&r);
    return r;
}

/* a - b, requires a >= b */
static Mag mag_sub(Mag a, Mag b) {
    Mag r = mag_new(a.n);
    u32 borrow = 0;
    for (size_t i = 0; i < a.n; i++) {
        u64 t = (u64)a.d[i] - (i < b.n ? b.d[i] : 0) - borrow;
        r.d[i] = (u32)t;
        borrow = (u32)(t >> 63);
    }
    mag_trim(&r);
    return r;
}

static Mag mag_mul(Mag a, Mag b) {
    if (a.n == 0 || b.n == 0) return mag_new(0);
    Mag r = mag_new(a.n + b.n);
    memset(r.d, 0, r.n * sizeof(u32));
    for (size_t i = 0; i < a.n; i++) {
        u64 c = 0, ai = a.d[i];
        if (ai == 0) continue;
        for (size_t j = 0; j < b.n; j++) {
            u64 t = ai * b.d[j] + r.d[i + j] + c;
            r.d[i + j] = (u32)t;
            c = t >> 32;
        }
        r.d[i + b.n] = (u32)c;
    }
    mag_trim(&r);
    return r;
}

static Mag mag_pow(Mag base, u32 e) {
    Mag result = mag_from_u64(1), b = mag_copy(base);
    while (e) {
        if (e & 1) {
            Mag t = mag_mul(result, b);
            mag_free(&result);
            result = t;
        }
        e >>= 1;
        if (e) {
            Mag t = mag_mul(b, b);
            mag_free(&b);
            b = t;
        }
    }
    mag_free(&b);
    return result;
}

/* a = a * m + add in place; the buffer must have room for one more limb. */
static void mag_mul_small_add(Mag *a, u32 m, u32 add) {
    u64 c = add;
    for (size_t i = 0; i < a->n; i++) {
        u64 t = (u64)a->d[i] * m + c;
        a->d[i] = (u32)t;
        c = t >> 32;
    }
    if (c) a->d[a->n++] = (u32)c;
}

/* a /= d in place, returns the remainder. */
static u32 mag_div_small(Mag *a, u32 d) {
    u64 r = 0;
    for (size_t i = a->n; i-- > 0;) {
        u64 cur = (r << 32) | a->d[i];
        a->d[i] = (u32)(cur / d);
        r = cur % d;
    }
    mag_trim(a);
    return (u32)r;
}

/* Knuth's algorithm D. b must be nonzero; q and r may be NULL. */
static void mag_divmod(Mag a, Mag b, Mag *q, Mag *r) {
    if (mag_cmp(a, b) < 0) {
        if (q) *q = mag_new(0);
        if (r) *r = mag_copy(a);
        return;
    }
    if (b.n == 1) {
        Mag qq = mag_copy(a);
        u32 rem = mag_div_small(&qq, b.d[0]);
        if (q)
            *q = qq;
        else
            mag_free(&qq);
        if (r) *r = mag_from_u64(rem);
        return;
    }
    size_t n = b.n, m = a.n - n;
    int s = __builtin_clz(b.d[n - 1]);
    u32 *vn = xmalloc(n * sizeof(u32)), *un = xmalloc((a.n + 1) * sizeof(u32));
    if (s) {
        for (size_t i = n - 1; i > 0; i--) vn[i] = (b.d[i] << s) | (b.d[i - 1] >> (32 - s));
        vn[0] = b.d[0] << s;
        un[a.n] = a.d[a.n - 1] >> (32 - s);
        for (size_t i = a.n - 1; i > 0; i--) un[i] = (a.d[i] << s) | (a.d[i - 1] >> (32 - s));
        un[0] = a.d[0] << s;
    } else {
        memcpy(vn, b.d, n * sizeof(u32));
        memcpy(un, a.d, a.n * sizeof(u32));
        un[a.n] = 0;
    }
    Mag qq = mag_new(m + 1);
    for (size_t j = m + 1; j-- > 0;) {
        u64 num = ((u64)un[j + n] << 32) | un[j + n - 1];
        u64 qhat = num / vn[n - 1], rhat = num % vn[n - 1];
        while (qhat >> 32 || qhat * vn[n - 2] > ((rhat << 32) | un[j + n - 2])) {
            qhat--;
            rhat += vn[n - 1];
            if (rhat >> 32) break;
        }
        /* un[j..j+n] -= qhat * vn */
        u64 carry = 0;
        u32 borrow = 0;
        for (size_t i = 0; i < n; i++) {
            u64 p = qhat * vn[i] + carry;
            carry = p >> 32;
            u64 t = (u64)un[i + j] - (u32)p - borrow;
            un[i + j] = (u32)t;
            borrow = (u32)(t >> 63);
        }
        u64 t = (u64)un[j + n] - carry - borrow;
        un[j + n] = (u32)t;
        if (t >> 63) { /* qhat was one too large: add vn back */
            qhat--;
            u64 c = 0;
            for (size_t i = 0; i < n; i++) {
                c += (u64)un[i + j] + vn[i];
                un[i + j] = (u32)c;
                c >>= 32;
            }
            un[j + n] += (u32)c;
        }
        qq.d[j] = (u32)qhat;
    }
    if (q) {
        mag_trim(&qq);
        *q = qq;
    } else {
        mag_free(&qq);
    }
    if (r) {
        Mag rr = mag_new(n);
        if (s) {
            for (size_t i = 0; i + 1 < n; i++) rr.d[i] = (un[i] >> s) | (un[i + 1] << (32 - s));
            rr.d[n - 1] = un[n - 1] >> s;
        } else {
            memcpy(rr.d, un, n * sizeof(u32));
        }
        mag_trim(&rr);
        *r = rr;
    }
    free(vn);
    free(un);
}

static int mag_bitlen(Mag a) {
    return a.n == 0 ? 0 : (int)(a.n - 1) * 32 + 32 - __builtin_clz(a.d[a.n - 1]);
}

/* floor(a / 2^k), assumed to fit in 64 bits */
static u64 mag_bits_at(Mag a, int k) {
    size_t idx = (size_t)k / 32;
    u128 w = 0;
    for (size_t t = 3; t-- > 0;) {
        w <<= 32;
        if (idx + t < a.n) w |= a.d[idx + t];
    }
    return (u64)(w >> (k % 32));
}

/* x*u + y*v, known to be nonnegative and at most u */
static Mag mag_lincomb(Mag u, Mag v, i64 x, i64 y) {
    Mag r = mag_new(u.n);
    i128 c = 0;
    for (size_t i = 0; i < u.n; i++) {
        c += (i128)x * u.d[i] + (i128)y * (i < v.n ? v.d[i] : 0);
        r.d[i] = (u32)c;
        c >>= 32; /* arithmetic shift */
    }
    mag_trim(&r);
    return r;
}

/* Lehmer's gcd (Knuth 4.5.2, algorithm L) on 62-bit leading parts: each round
 * simulates many Euclid steps on single words and applies them with two linear
 * combinations, so the whole gcd is quadratic in the length. */
static Mag mag_gcd(Mag a, Mag b) {
    Mag u = mag_copy(a), v = mag_copy(b);
    if (mag_cmp(u, v) < 0) {
        Mag t = u;
        u = v;
        v = t;
    }
    for (;;) {
        if (v.n == 0) {
            mag_free(&v);
            return u;
        }
        if (v.n <= 2) {
            u64 x = v.d[0] | (v.n > 1 ? (u64)v.d[1] << 32 : 0), y = 0;
            for (size_t i = u.n; i-- > 0;) y = (u64)((((u128)y << 32) | u.d[i]) % x);
            while (y) {
                u64 t = x % y;
                x = y;
                y = t;
            }
            mag_free(&u);
            mag_free(&v);
            return mag_from_u64(x);
        }
        int k = mag_bitlen(u) - 62;
        i64 uh = (i64)mag_bits_at(u, k), vh = (i64)mag_bits_at(v, k);
        i64 A = 1, B = 0, C = 0, D = 1;
        for (;;) {
            i64 d1 = vh + C, d2 = vh + D;
            if (d1 <= 0 || d2 <= 0) break;
            i64 n1 = uh + A, n2 = uh + B;
            if (n1 < 0 || n2 < 0) break;
            i64 q = n1 / d1;
            if (q != n2 / d2) break;
            i64 t = A - q * C;
            A = C;
            C = t;
            t = B - q * D;
            B = D;
            D = t;
            t = uh - q * vh;
            uh = vh;
            vh = t;
        }
        if (B == 0) { /* no progress on the leading words: one full division step */
            Mag r;
            mag_divmod(u, v, NULL, &r);
            mag_free(&u);
            u = v;
            v = r;
        } else {
            Mag t = mag_lincomb(u, v, A, B), w = mag_lincomb(u, v, C, D);
            mag_free(&u);
            mag_free(&v);
            u = t;
            v = w;
        }
    }
}

/* Decimal digits of a, NUL-terminated; *len receives the length. */
static char *mag_to_dec(Mag a, size_t *len) {
    char *s = xmalloc(a.n * 10 + 2);
    if (a.n == 0) {
        strcpy(s, "0");
        *len = 1;
        return s;
    }
    Mag t = mag_copy(a);
    u32 *chunks = xmalloc((a.n * 10 / 9 + 2) * sizeof(u32));
    size_t nc = 0;
    while (t.n) chunks[nc++] = mag_div_small(&t, 1000000000u);
    mag_free(&t);
    size_t n = (size_t)sprintf(s, "%u", chunks[nc - 1]);
    for (size_t i = nc - 1; i-- > 0;) n += (size_t)sprintf(s + n, "%09u", chunks[i]);
    free(chunks);
    *len = n;
    return s;
}

/* The decimal digits in s[0..len), skipping a '.' */
static Mag mag_from_dec(const char *s, size_t len) {
    Mag r = mag_new(len / 9 + 2);
    r.n = 0;
    for (size_t i = 0; i < len; i++)
        if (s[i] != '.') mag_mul_small_add(&r, 10, (u32)(s[i] - '0'));
    return r;
}

static Mag mag_pow10(int k) {
    Mag r = mag_new((size_t)k / 9 + 2);
    r.n = 0;
    mag_mul_small_add(&r, 1, 1);
    for (int i = 0; i < k; i++) mag_mul_small_add(&r, 10, 0);
    return r;
}

/* floor((2n + d) / 2d): n/d rounded to the nearest integer, halves up */
static Mag mag_round(Mag n, Mag d) {
    Mag n2 = mag_add(n, n), d2 = mag_add(d, d), num = mag_add(n2, d), q;
    mag_divmod(num, d2, &q, NULL);
    mag_free(&n2);
    mag_free(&d2);
    mag_free(&num);
    return q;
}

/* ---------------------------------------------------------------- rationals */

/* In lowest terms with den > 0; zero is 0/1 and never negative. */
typedef struct {
    int neg;
    Mag num, den;
} Rat;

static void rat_free(Rat *a) {
    mag_free(&a->num);
    mag_free(&a->den);
}

static Rat rat_copy(const Rat *a) {
    Rat r = {a->neg, mag_copy(a->num), mag_copy(a->den)};
    return r;
}

/* Takes ownership of n and d. */
static Rat rat_int(int neg, Mag n) {
    Rat r = {n.n ? neg : 0, n, mag_from_u64(1)};
    return r;
}

/* Reduces n/d; takes ownership of n and d (d nonzero). */
static Rat rat_make(int neg, Mag n, Mag d) {
    if (n.n == 0) {
        mag_free(&d);
        return rat_int(0, n);
    }
    if (!mag_is_one(d)) {
        Mag g = mag_gcd(n, d);
        if (!mag_is_one(g)) {
            Mag nn, dd;
            mag_divmod(n, g, &nn, NULL);
            mag_divmod(d, g, &dd, NULL);
            mag_free(&n);
            mag_free(&d);
            n = nn;
            d = dd;
        }
        mag_free(&g);
    }
    Rat r = {neg, n, d};
    return r;
}

static Rat rat_literal(const char *s, size_t len) {
    const char *dot = memchr(s, '.', len);
    int places = dot ? (int)(len - (size_t)(dot - s) - 1) : 0;
    return rat_make(0, mag_from_dec(s, len), mag_pow10(places));
}

/* a + b, or a - b when negate_b is set */
static Rat rat_add(const Rat *a, const Rat *b, int negate_b) {
    int bneg = b->num.n ? b->neg ^ negate_b : 0;
    Mag x = mag_mul(a->num, b->den), y = mag_mul(b->num, a->den), den = mag_mul(a->den, b->den);
    Rat r;
    if (a->neg == bneg) {
        r = rat_make(a->neg, mag_add(x, y), den);
    } else if (mag_cmp(x, y) >= 0) {
        r = rat_make(a->neg, mag_sub(x, y), den);
    } else {
        r = rat_make(bneg, mag_sub(y, x), den);
    }
    mag_free(&x);
    mag_free(&y);
    return r;
}

static Rat rat_mul(const Rat *a, const Rat *b) {
    return rat_make(a->neg != b->neg, mag_mul(a->num, b->num), mag_mul(a->den, b->den));
}

enum { OK, ERR_UNDEFINED, ERR_DIV_ZERO, ERR_NON_INTEGER, ERR_TOO_LARGE };

static int rat_div(const Rat *a, const Rat *b, Rat *out) {
    if (b->num.n == 0) return ERR_DIV_ZERO;
    *out = rat_make(a->neg != b->neg, mag_mul(a->num, b->den), mag_mul(a->den, b->num));
    return OK;
}

static int rat_pow(const Rat *a, const Rat *b, Rat *out) {
    if (!mag_is_one(b->den)) return ERR_NON_INTEGER;
    if (b->num.n > 1 || (b->num.n == 1 && b->num.d[0] > 1000)) return ERR_TOO_LARGE;
    u32 e = b->num.n ? b->num.d[0] : 0;
    if (e == 0) {
        *out = rat_int(0, mag_from_u64(1));
        return OK;
    }
    if (b->neg && a->num.n == 0) return ERR_DIV_ZERO;
    /* a power of a reduced fraction is reduced */
    Mag pn = mag_pow(a->num, e), pd = mag_pow(a->den, e);
    out->neg = a->neg && (e & 1);
    out->num = b->neg ? pd : pn;
    out->den = b->neg ? pn : pd;
    return OK;
}

/* floor(a) if up == 0, ceil(a) if up == 1 */
static Rat rat_floor_ceil(const Rat *a, int up) {
    Mag q, r;
    mag_divmod(a->num, a->den, &q, &r);
    if (r.n && a->neg != up) {
        Mag one = mag_from_u64(1), t = mag_add(q, one);
        mag_free(&one);
        mag_free(&q);
        q = t;
    }
    mag_free(&r);
    return rat_int(a->neg, q);
}

static void put_mag(Mag a, FILE *out) {
    size_t len;
    char *s = mag_to_dec(a, &len);
    fwrite(s, 1, len, out);
    free(s);
}

static void put_rat(const Rat *a, FILE *out) {
    if (a->neg) putc('-', out);
    put_mag(a->num, out);
    if (!mag_is_one(a->den)) {
        putc('/', out);
        put_mag(a->den, out);
    }
}

/* a rounded to k decimal places, halves away from zero */
static void put_places(const Rat *a, int k, FILE *out) {
    Mag p10 = mag_pow10(k), scaled = mag_mul(a->num, p10), r = mag_round(scaled, a->den);
    size_t len;
    char *digits = mag_to_dec(r, &len);
    if (a->neg && r.n) putc('-', out);
    if (k == 0) {
        fwrite(digits, 1, len, out);
    } else {
        /* pad to at least k + 1 digits so that the integer part is never empty */
        size_t width = len > (size_t)k ? len : (size_t)k + 1;
        char *padded = xmalloc(width);
        memset(padded, '0', width - len);
        memcpy(padded + width - len, digits, len);
        fwrite(padded, 1, width - (size_t)k, out);
        putc('.', out);
        fwrite(padded + width - (size_t)k, 1, (size_t)k, out);
        free(padded);
    }
    free(digits);
    mag_free(&p10);
    mag_free(&scaled);
    mag_free(&r);
}

/* ---------------------------------------------------------------- variables */

typedef struct Var {
    char *name;
    Rat val;
    struct Var *next;
} Var;

#define NBUCKETS 4096
static Var *buckets[NBUCKETS];

static Var **var_slot(const char *s, size_t len) {
    u32 h = 2166136261u;
    for (size_t i = 0; i < len; i++) h = (h ^ (unsigned char)s[i]) * 16777619u;
    Var **p = &buckets[h % NBUCKETS];
    while (*p && !(strlen((*p)->name) == len && memcmp((*p)->name, s, len) == 0)) p = &(*p)->next;
    return p;
}

static void var_set(const char *s, size_t len, Rat val) {
    Var **p = var_slot(s, len);
    if (*p) {
        rat_free(&(*p)->val);
        (*p)->val = val;
        return;
    }
    Var *v = xmalloc(sizeof *v);
    v->name = xmalloc(len + 1);
    memcpy(v->name, s, len);
    v->name[len] = '\0';
    v->val = val;
    v->next = NULL;
    *p = v;
}

/* ---------------------------------------------------------------- lexer / parser */

enum { T_NUM = 'n', T_NAME = 'a', T_END = 0 }; /* operators are their own character */

typedef struct {
    int kind;
    const char *s;
    size_t len;
} Tok;

static int is_digit(char c) { return c >= '0' && c <= '9'; }
static int is_name_start(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
}

/* Fills toks (room for len + 1 entries); returns the token count without the
 * T_END marker, or -1 on an invalid character. */
static int lex(const char *s, size_t len, Tok *toks) {
    int n = 0;
    size_t i = 0;
    while (i < len) {
        char c = s[i];
        size_t j = i + 1;
        int kind;
        if (c == ' ' || c == '\t') {
            i++;
            continue;
        } else if (is_digit(c)) {
            kind = T_NUM;
            while (j < len && is_digit(s[j])) j++;
            if (j + 1 < len && s[j] == '.' && is_digit(s[j + 1])) {
                j += 2;
                while (j < len && is_digit(s[j])) j++;
            }
        } else if (is_name_start(c)) {
            kind = T_NAME;
            while (j < len && (is_name_start(s[j]) || is_digit(s[j]))) j++;
        } else if (c && strchr("+-*/^()=:", c)) {
            kind = c;
        } else {
            return -1;
        }
        toks[n].kind = kind;
        toks[n].s = s + i;
        toks[n].len = j - i;
        n++;
        i = j;
    }
    toks[n].kind = T_END;
    return n;
}

/* Function names map to a one-letter code; 0 means "not a function". */
static int func_code(const Tok *t) {
    static const char *names[] = {"floor", "ceil", "round", "abs", "num", "den"};
    if (t->kind != T_NAME) return 0;
    for (int i = 0; i < 6; i++)
        if (strlen(names[i]) == t->len && memcmp(names[i], t->s, t->len) == 0) return "fcrand"[i];
    return 0;
}

enum { N_NUM, N_VAR, N_NEG, N_BIN, N_FUNC };

typedef struct {
    int kind;
    int op;           /* N_BIN: operator; N_FUNC: function code */
    int l, r;         /* children */
    const Tok *tok;   /* N_NUM, N_VAR */
} Node;

typedef struct {
    const Tok *t;
    int p;
    Node *nodes;
    int count;
} Parser;

static int add_node(Parser *ps, int kind, int op, int l, int r, const Tok *tok) {
    Node *nd = &ps->nodes[ps->count];
    nd->kind = kind;
    nd->op = op;
    nd->l = l;
    nd->r = r;
    nd->tok = tok;
    return ps->count++;
}

static int at(const Parser *ps, int kind) { return ps->t[ps->p].kind == kind; }

/* Each rule returns a node index, or -1 on a syntax error. */
static int parse_expr(Parser *ps);
static int parse_factor(Parser *ps);

static int parse_atom(Parser *ps) {
    const Tok *tk = &ps->t[ps->p];
    if (tk->kind == T_NUM || (tk->kind == T_NAME && !func_code(tk))) {
        ps->p++;
        return add_node(ps, tk->kind == T_NUM ? N_NUM : N_VAR, 0, -1, -1, tk);
    }
    int f = func_code(tk);
    if (f) {
        ps->p++;
        if (!at(ps, '(')) return -1;
    } else if (tk->kind != '(') {
        return -1;
    }
    ps->p++;
    int e = parse_expr(ps);
    if (e < 0 || !at(ps, ')')) return -1;
    ps->p++;
    return f ? add_node(ps, N_FUNC, f, e, -1, NULL) : e;
}

static int parse_power(Parser *ps) {
    int base = parse_atom(ps);
    if (base < 0 || !at(ps, '^')) return base;
    ps->p++;
    int e = parse_factor(ps);
    return e < 0 ? -1 : add_node(ps, N_BIN, '^', base, e, NULL);
}

static int parse_factor(Parser *ps) {
    if (!at(ps, '-')) return parse_power(ps);
    ps->p++;
    int c = parse_factor(ps);
    return c < 0 ? -1 : add_node(ps, N_NEG, 0, c, -1, NULL);
}

static int parse_term(Parser *ps) {
    int l = parse_factor(ps);
    while (l >= 0 && (at(ps, '*') || at(ps, '/'))) {
        int op = ps->t[ps->p++].kind;
        int r = parse_factor(ps);
        l = r < 0 ? -1 : add_node(ps, N_BIN, op, l, r, NULL);
    }
    return l;
}

static int parse_expr(Parser *ps) {
    int l = parse_term(ps);
    while (l >= 0 && (at(ps, '+') || at(ps, '-'))) {
        int op = ps->t[ps->p++].kind;
        int r = parse_term(ps);
        l = r < 0 ? -1 : add_node(ps, N_BIN, op, l, r, NULL);
    }
    return l;
}

/* ---------------------------------------------------------------- evaluation */

static const Tok *undefined_name;

static int eval(const Node *nodes, int id, Rat *out) {
    const Node *nd = &nodes[id];
    int err;
    switch (nd->kind) {
        case N_NUM:
            *out = rat_literal(nd->tok->s, nd->tok->len);
            return OK;
        case N_VAR: {
            Var *v = *var_slot(nd->tok->s, nd->tok->len);
            if (!v) {
                undefined_name = nd->tok;
                return ERR_UNDEFINED;
            }
            *out = rat_copy(&v->val);
            return OK;
        }
        case N_NEG:
            if ((err = eval(nodes, nd->l, out))) return err;
            if (out->num.n) out->neg = !out->neg;
            return OK;
        case N_FUNC: {
            Rat a;
            if ((err = eval(nodes, nd->l, &a))) return err;
            switch (nd->op) {
                case 'f': *out = rat_floor_ceil(&a, 0); break;
                case 'c': *out = rat_floor_ceil(&a, 1); break;
                case 'r': *out = rat_int(a.neg, mag_round(a.num, a.den)); break;
                case 'a':
                    *out = rat_copy(&a);
                    out->neg = 0;
                    break;
                case 'n': *out = rat_int(a.neg, mag_copy(a.num)); break;
                default: *out = rat_int(0, mag_copy(a.den)); break;
            }
            rat_free(&a);
            return OK;
        }
        default: { /* N_BIN */
            Rat a, b;
            if ((err = eval(nodes, nd->l, &a))) return err;
            if ((err = eval(nodes, nd->r, &b))) {
                rat_free(&a);
                return err;
            }
            switch (nd->op) {
                case '+': *out = rat_add(&a, &b, 0); break;
                case '-': *out = rat_add(&a, &b, 1); break;
                case '*': *out = rat_mul(&a, &b); break;
                case '/': err = rat_div(&a, &b, out); break;
                default: err = rat_pow(&a, &b, out); break;
            }
            rat_free(&a);
            rat_free(&b);
            return err;
        }
    }
}

/* Handles one non-blank line. toks and nodes have room for len + 1 entries. */
static void run_line(const char *line, size_t len, Tok *toks, Node *nodes, FILE *out) {
    int nt = lex(line, len, toks);
    if (nt == 0) return; /* blank */
    Parser ps = {toks, 0, nodes, 0};
    const Tok *target = NULL;
    int places = -1, root = -1;
    if (nt > 0) {
        if (toks[0].kind == T_NAME && !func_code(&toks[0]) && toks[1].kind == '=') {
            target = &toks[0];
            ps.p = 2;
        }
        root = parse_expr(&ps);
        if (root >= 0 && !target && at(&ps, ':')) {
            const Tok *pt = &ps.t[++ps.p];
            int v = 0;
            if (pt->kind == T_NUM && !memchr(pt->s, '.', pt->len)) {
                for (size_t i = 0; i < pt->len && v <= 100; i++) v = v * 10 + (pt->s[i] - '0');
                if (v <= 100) places = v;
            }
            if (places < 0) root = -1;
            ps.p++;
        }
        if (root >= 0 && !at(&ps, T_END)) root = -1;
    }
    if (root < 0) {
        fputs("ERROR syntax\n", out);
        return;
    }

    Rat v;
    switch (eval(nodes, root, &v)) {
        case OK:
            if (places >= 0) {
                put_places(&v, places, out);
                rat_free(&v);
            } else {
                put_rat(&v, out);
                if (target)
                    var_set(target->s, target->len, v);
                else
                    rat_free(&v);
            }
            putc('\n', out);
            break;
        case ERR_UNDEFINED:
            fprintf(out, "ERROR undefined variable %.*s\n", (int)undefined_name->len,
                    undefined_name->s);
            break;
        case ERR_DIV_ZERO: fputs("ERROR division by zero\n", out); break;
        case ERR_NON_INTEGER: fputs("ERROR non-integer exponent\n", out); break;
        default: fputs("ERROR exponent too large\n", out); break;
    }
}

static char *read_all(size_t *len) {
    size_t cap = 1 << 16, n = 0, r;
    char *buf = xmalloc(cap);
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
    char *data = read_all(&len);
    static char outbuf[1 << 16];
    setvbuf(stdout, outbuf, _IOFBF, sizeof outbuf);

    size_t cap = 0;
    Tok *toks = NULL;
    Node *nodes = NULL;
    for (size_t start = 0; start < len;) {
        const char *nl = memchr(data + start, '\n', len - start);
        size_t end = nl ? (size_t)(nl - data) : len;
        size_t n = end - start;
        if (n + 1 > cap) {
            cap = n + 1;
            free(toks);
            free(nodes);
            toks = xmalloc(cap * sizeof *toks);
            nodes = xmalloc(cap * sizeof *nodes);
        }
        run_line(data + start, n, toks, nodes, stdout);
        start = end + 1;
    }
    fflush(stdout);
    return 0;
}
