```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

typedef uint32_t u32;
typedef uint64_t u64;
typedef int64_t i64;
typedef __int128 i128;

/* ---------------- arena (reset every line) ---------------- */
typedef struct Block { struct Block *next; size_t cap, used; char *data; } Block;
static Block *fblock = NULL, *cblock = NULL;

static void *aalloc(size_t bytes) {
    bytes = (bytes + 15) & ~(size_t)15;
    if (!fblock) {
        fblock = malloc(sizeof(Block));
        fblock->next = NULL; fblock->cap = (size_t)1 << 22; fblock->used = 0;
        fblock->data = malloc(fblock->cap);
        cblock = fblock;
    }
    for (;;) {
        if (cblock->used + bytes <= cblock->cap) {
            void *p = cblock->data + cblock->used;
            cblock->used += bytes;
            return p;
        }
        if (!cblock->next) {
            Block *b = malloc(sizeof(Block));
            b->next = NULL;
            b->cap = bytes > ((size_t)1 << 22) ? bytes : ((size_t)1 << 22);
            b->used = 0;
            b->data = malloc(b->cap);
            cblock->next = b;
        }
        cblock = cblock->next;
        cblock->used = 0;
    }
}
static void arena_reset(void) {
    if (fblock) { cblock = fblock; fblock->used = 0; }
}

/* ---------------- big unsigned/signed integers, base 2^32 ---------------- */
typedef struct { int neg; int n; u32 *d; } Big;

static Big bmk(int n) {
    Big r;
    int cap = n > 0 ? n : 1;
    r.neg = 0; r.n = n;
    r.d = aalloc(sizeof(u32) * cap);
    memset(r.d, 0, sizeof(u32) * cap);
    return r;
}
static void btrim(Big *x) {
    while (x->n > 0 && x->d[x->n - 1] == 0) x->n--;
    if (x->n == 0) x->neg = 0;
}
static Big bfromu64(u64 v) {
    Big r = bmk(2);
    r.d[0] = (u32)v; r.d[1] = (u32)(v >> 32);
    btrim(&r);
    return r;
}
static u64 btou64(const Big *x) {
    u64 v = 0;
    if (x->n > 0) v = x->d[0];
    if (x->n > 1) v |= (u64)x->d[1] << 32;
    return v;
}
static int mcmp(const Big *a, const Big *b) {
    if (a->n != b->n) return a->n < b->n ? -1 : 1;
    for (int i = a->n - 1; i >= 0; i--)
        if (a->d[i] != b->d[i]) return a->d[i] < b->d[i] ? -1 : 1;
    return 0;
}
static Big madd(const Big *a, const Big *b) {
    const Big *x = a, *y = b;
    if (x->n < y->n) { x = b; y = a; }
    Big r = bmk(x->n + 1);
    u64 c = 0;
    for (int i = 0; i < x->n; i++) {
        u64 s = (u64)x->d[i] + (i < y->n ? y->d[i] : 0) + c;
        r.d[i] = (u32)s; c = s >> 32;
    }
    r.d[x->n] = (u32)c;
    btrim(&r);
    return r;
}
static Big msub(const Big *a, const Big *b) { /* requires |a| >= |b| */
    Big r = bmk(a->n);
    i64 br = 0;
    for (int i = 0; i < a->n; i++) {
        i64 t = (i64)a->d[i] - (i < b->n ? (i64)b->d[i] : 0) - br;
        if (t < 0) { t += (i64)1 << 32; br = 1; } else br = 0;
        r.d[i] = (u32)t;
    }
    btrim(&r);
    return r;
}
static Big mmul(const Big *a, const Big *b) {
    Big r = bmk(a->n + b->n);
    for (int i = 0; i < a->n; i++) {
        u64 c = 0;
        for (int j = 0; j < b->n; j++) {
            u64 t = (u64)a->d[i] * b->d[j] + r.d[i + j] + c;
            r.d[i + j] = (u32)t; c = t >> 32;
        }
        r.d[i + b->n] = (u32)c;
    }
    btrim(&r);
    return r;
}
static Big babs(Big x) { x.neg = 0; return x; }
static Big bneg(Big x) { if (x.n) x.neg = !x.neg; return x; }
static Big mkbig(Big m, int neg) { m.neg = (neg && m.n > 0) ? 1 : 0; return m; }
static Big badd(Big a, Big b) {
    Big r;
    if (a.neg == b.neg) { r = madd(&a, &b); r.neg = a.neg; }
    else if (mcmp(&a, &b) >= 0) { r = msub(&a, &b); r.neg = a.neg; }
    else { r = msub(&b, &a); r.neg = b.neg; }
    btrim(&r);
    return r;
}
static Big bmul(Big a, Big b) {
    Big r = mmul(&a, &b);
    r.neg = (a.neg != b.neg);
    btrim(&r);
    return r;
}

/* magnitude division (Knuth D); inputs normalized, v nonzero */
static void mdivmod(const Big *u, const Big *v, Big *q, Big *r) {
    if (mcmp(u, v) < 0) {
        *q = bmk(0);
        *r = bmk(u->n);
        memcpy(r->d, u->d, sizeof(u32) * u->n);
        r->n = u->n; btrim(r);
        return;
    }
    if (v->n == 1) {
        u64 d = v->d[0];
        Big qq = bmk(u->n);
        u64 rem = 0;
        for (int i = u->n - 1; i >= 0; i--) {
            u64 cur = (rem << 32) | u->d[i];
            qq.d[i] = (u32)(cur / d);
            rem = cur % d;
        }
        btrim(&qq);
        *q = qq; *r = bfromu64(rem);
        return;
    }
    int n = v->n, m = u->n - n;
    int s = __builtin_clz(v->d[n - 1]);
    Big vn = bmk(n), un = bmk(u->n + 1);
    for (int i = n - 1; i > 0; i--)
        vn.d[i] = (v->d[i] << s) | (u32)((u64)v->d[i - 1] >> (32 - s));
    vn.d[0] = v->d[0] << s;
    un.d[u->n] = (u32)((u64)u->d[u->n - 1] >> (32 - s));
    for (int i = u->n - 1; i > 0; i--)
        un.d[i] = (u->d[i] << s) | (u32)((u64)u->d[i - 1] >> (32 - s));
    un.d[0] = u->d[0] << s;

    Big qd = bmk(m + 1);
    u64 vtop = vn.d[n - 1], vsec = vn.d[n - 2];
    for (int j = m; j >= 0; j--) {
        u64 num = ((u64)un.d[j + n] << 32) | un.d[j + n - 1];
        u64 qhat = num / vtop, rhat = num % vtop;
        while (qhat >= ((u64)1 << 32) || qhat * vsec > ((rhat << 32) | un.d[j + n - 2])) {
            qhat--; rhat += vtop;
            if (rhat >= ((u64)1 << 32)) break;
        }
        i64 k = 0, t;
        for (int i = 0; i < n; i++) {
            u64 p = qhat * vn.d[i];
            t = (i64)un.d[i + j] - k - (i64)(p & 0xFFFFFFFFu);
            un.d[i + j] = (u32)t;
            k = (i64)(p >> 32) - (t >> 32);
        }
        t = (i64)un.d[j + n] - k;
        un.d[j + n] = (u32)t;
        qd.d[j] = (u32)qhat;
        if (t < 0) {
            qd.d[j]--;
            u64 c = 0;
            for (int i = 0; i < n; i++) {
                u64 s2 = (u64)un.d[i + j] + vn.d[i] + c;
                un.d[i + j] = (u32)s2; c = s2 >> 32;
            }
            un.d[j + n] = (u32)((u64)un.d[j + n] + c);
        }
    }
    Big rr = bmk(n);
    for (int i = 0; i < n; i++)
        rr.d[i] = (un.d[i] >> s) | (u32)((u64)un.d[i + 1] << (32 - s));
    btrim(&qd); btrim(&rr);
    *q = qd; *r = rr;
}

static int bitlen(const Big *x) {
    if (!x->n) return 0;
    return 32 * (x->n - 1) + 32 - __builtin_clz(x->d[x->n - 1]);
}
/* floor(x / 2^k), assumed to fit in 63 bits */
static i64 getbits(const Big *x, int k) {
    int i = k / 32, off = k % 32;
    u64 v = 0;
    if (i < x->n) v = (u64)(x->d[i] >> off);
    if (i + 1 < x->n) v |= (u64)x->d[i + 1] << (32 - off);
    return (i64)v;
}
/* out = A*x + B*y (nonnegative result) */
static void apply2(const Big *x, const Big *y, i64 A, i64 B, Big *out) {
    int L = (x->n > y->n ? x->n : y->n) + 2;
    i128 carry = 0;
    for (int i = 0; i < L; i++) {
        i128 xi = i < x->n ? (i128)x->d[i] : 0;
        i128 yi = i < y->n ? (i128)y->d[i] : 0;
        i128 t = (i128)A * xi + (i128)B * yi + carry;
        out->d[i] = (u32)t;
        carry = t >> 32;
    }
    out->n = L;
    btrim(out);
}
static void euclid_step(Big *x, Big *y, Big *sx, Big *sy) {
    Big qq, rr;
    mdivmod(x, y, &qq, &rr);
    memcpy(sx->d, y->d, sizeof(u32) * y->n); sx->n = y->n;
    memcpy(sy->d, rr.d, sizeof(u32) * rr.n); sy->n = rr.n;
    Big t = *x; *x = *sx; *sx = t;
    t = *y; *y = *sy; *sy = t;
}
/* Lehmer gcd of magnitudes */
static Big mgcd(const Big *a, const Big *b) {
    const Big *p = a, *q = b;
    if (mcmp(a, b) < 0) { p = b; q = a; }
    int cap = p->n + 2;
    Big x = bmk(cap);
    memcpy(x.d, p->d, sizeof(u32) * p->n); x.n = p->n;
    Big y = bmk(cap);
    memcpy(y.d, q->d, sizeof(u32) * q->n); y.n = q->n;
    Big sx = bmk(cap), sy = bmk(cap);
    while (y.n > 0) {
        if (x.n <= 2) {
            u64 u = btou64(&x), v = btou64(&y);
            while (v) { u64 tt = u % v; u = v; v = tt; }
            return bfromu64(u);
        }
        if (y.n <= 2) { euclid_step(&x, &y, &sx, &sy); continue; }
        int k = bitlen(&x) - 31;
        i64 X = getbits(&x, k), Y = getbits(&y, k);
        i64 A = 1, B = 0, C = 0, D = 1;
        int steps = 0;
        for (;;) {
            i64 dC = Y + C, dD = Y + D;
            if (dC <= 0 || dD <= 0) break;
            if (X + A < 0 || X + B < 0) break;
            i64 q1 = (X + A) / dC, q2 = (X + B) / dD;
            if (q1 != q2) break;
            i64 T = A - q1 * C; A = C; C = T;
            T = B - q1 * D; B = D; D = T;
            T = X - q1 * Y; X = Y; Y = T;
            steps++;
        }
        if (steps == 0) { euclid_step(&x, &y, &sx, &sy); continue; }
        apply2(&x, &y, A, B, &sx);
        apply2(&x, &y, C, D, &sy);
        Big t = x; x = sx; sx = t;
        t = y; y = sy; sy = t;
        if (mcmp(&x, &y) < 0) { t = x; x = y; y = t; }
    }
    Big r = bmk(x.n);
    memcpy(r.d, x.d, sizeof(u32) * x.n); r.n = x.n;
    return r;
}

static Big mpow(const Big *x, long m) {
    Big r = bfromu64(1);
    Big b = babs(*x);
    while (m > 0) {
        if (m & 1) r = mmul(&r, &b);
        m >>= 1;
        if (m > 0) b = mmul(&b, &b);
    }
    return r;
}

static Big dec_to_big(const char *s, int len) {
    Big r = bfromu64(0);
    Big ten = bfromu64(10);
    for (int i = 0; i < len; i++) {
        Big t = mmul(&r, &ten);
        Big dg = bfromu64((u64)(s[i] - '0'));
        r = madd(&t, &dg);
    }
    return r;
}

static char *to_dec(const Big *x) {
    int cap = x->n * 10 + 32;
    char *buf = aalloc(cap);
    if (x->n == 0) { strcpy(buf, "0"); return buf; }
    u32 *t = aalloc(sizeof(u32) * x->n);
    memcpy(t, x->d, sizeof(u32) * x->n);
    int tn = x->n;
    u32 *ch = aalloc(sizeof(u32) * (2 * x->n + 4));
    int nc = 0;
    while (tn > 0) {
        u64 rem = 0;
        for (int i = tn - 1; i >= 0; i--) {
            u64 cur = (rem << 32) | t[i];
            t[i] = (u32)(cur / 1000000000u);
            rem = cur % 1000000000u;
        }
        ch[nc++] = (u32)rem;
        while (tn > 0 && t[tn - 1] == 0) tn--;
    }
    int p = sprintf(buf, "%u", ch[nc - 1]);
    for (int i = nc - 2; i >= 0; i--) p += sprintf(buf + p, "%09u", ch[i]);
    return buf;
}

/* ---------------- rationals ---------------- */
typedef struct { Big p, q; } Rat;

static Rat fixzero(Rat r) {
    if (r.p.n == 0) { r.p.neg = 0; r.q = bfromu64(1); }
    return r;
}
static Rat mkint(Big x) { Rat r; r.p = x; r.q = bfromu64(1); return r; }

static Rat rat_norm(Big p, Big q) {
    Big g = mgcd(&p, &q);
    if (!(g.n == 1 && g.d[0] == 1)) {
        Big p2, q2, t;
        mdivmod(&p, &g, &p2, &t);
        mdivmod(&q, &g, &q2, &t);
        p = mkbig(p2, p.neg);
        q = q2;
    }
    Rat r; r.p = p; r.q = q;
    return fixzero(r);
}

static Rat rat_add(Rat a, Rat b) {
    Big g = mgcd(&a.q, &b.q);
    Rat r;
    if (g.n == 1 && g.d[0] == 1) {
        r.p = badd(bmul(a.p, b.q), bmul(b.p, a.q));
        r.q = bmul(a.q, b.q);
        return fixzero(r);
    }
    Big t, bqg, aqg;
    mdivmod(&b.q, &g, &bqg, &t);
    mdivmod(&a.q, &g, &aqg, &t);
    Big num = badd(bmul(a.p, bqg), bmul(b.p, aqg));
    Big g2 = mgcd(&num, &g);
    Big numq, t2, bq2;
    mdivmod(&num, &g2, &numq, &t2);
    numq = mkbig(numq, num.neg);
    mdivmod(&b.q, &g2, &bq2, &t2);
    r.p = numq;
    r.q = bmul(aqg, bq2);
    return fixzero(r);
}

static Rat rat_mul(Rat a, Rat b) {
    Big g1 = mgcd(&a.p, &b.q);
    Big g2 = mgcd(&b.p, &a.q);
    Big ap, bq, bp, aq, t;
    mdivmod(&a.p, &g1, &ap, &t);
    mdivmod(&b.q, &g1, &bq, &t);
    mdivmod(&b.p, &g2, &bp, &t);
    mdivmod(&a.q, &g2, &aq, &t);
    Rat r;
    r.p = mkbig(bmul(ap, bp), a.p.neg ^ b.p.neg);
    r.q = bmul(aq, bq);
    return fixzero(r);
}

static Rat rat_inv(Rat b) {
    Rat r;
    r.p = mkbig(b.q, b.p.neg);
    r.q = babs(b.p);
    return r;
}

static Rat rat_pow(Rat a, long n) {
    long m = n < 0 ? -n : n;
    Big P = mpow(&a.p, m), Q = mpow(&a.q, m);
    int negodd = a.p.neg && (m & 1);
    Rat r;
    if (n >= 0) { r.p = mkbig(P, negodd); r.q = Q; }
    else { r.p = mkbig(Q, negodd); r.q = P; }
    return fixzero(r);
}

static Rat rat_floor(Rat a) {
    Big mag = babs(a.p), qq, rr;
    mdivmod(&mag, &a.q, &qq, &rr);
    if (!a.p.neg) return mkint(qq);
    if (rr.n == 0) return mkint(mkbig(qq, 1));
    Big one = bfromu64(1);
    Big t = madd(&qq, &one);
    return mkint(mkbig(t, 1));
}
static Rat rat_ceil(Rat a) {
    Big mag = babs(a.p), qq, rr;
    mdivmod(&mag, &a.q, &qq, &rr);
    if (a.p.neg) return mkint(mkbig(qq, 1));
    if (rr.n == 0) return mkint(qq);
    Big one = bfromu64(1);
    return mkint(madd(&qq, &one));
}
static Rat rat_round(Rat a) {
    Big mag = babs(a.p);
    Big nu = madd(&mag, &mag);
    nu = madd(&nu, &a.q);
    Big de = madd(&a.q, &a.q);
    Big qq, rr;
    mdivmod(&nu, &de, &qq, &rr);
    return mkint(mkbig(qq, a.p.neg));
}

/* ---------------- tokens ---------------- */
enum { T_NUM, T_NAME, T_FUNC, T_OP, T_END };
typedef struct {
    int type; int op; int func;
    Rat val; char *name; int hasdot; long ival;
} Tok;
static Tok toks[8300];
static int ntok, pp;
static const char *fnames[6] = {"floor", "ceil", "round", "abs", "num", "den"};

static int isd(int c) { return c >= '0' && c <= '9'; }
static int isal(int c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_'; }
static int isaln(int c) { return isal(c) || isd(c); }

static int tokenize(const char *s) {
    static char dig[8192];
    ntok = 0;
    int i = 0;
    while (s[i]) {
        char c = s[i];
        if (c == ' ' || c == '\t') { i++; continue; }
        Tok t;
        memset(&t, 0, sizeof t);
        if (isd(c)) {
            int nd = 0; long iv = 0;
            while (isd(s[i])) {
                dig[nd++] = s[i];
                if (iv < 100000) iv = iv * 10 + (s[i] - '0');
                i++;
            }
            int fl = 0;
            if (s[i] == '.' && isd(s[i + 1])) {
                t.hasdot = 1; i++;
                while (isd(s[i])) { dig[nd++] = s[i++]; fl++; }
            }
            Big num = dec_to_big(dig, nd);
            Big ten = bfromu64(10);
            Big den = mpow(&ten, fl);
            t.val = rat_norm(num, den);
            t.ival = iv;
            t.type = T_NUM;
        } else if (isal(c)) {
            int st = i;
            while (isaln(s[i])) i++;
            int len = i - st;
            char *nm = aalloc(len + 1);
            memcpy(nm, s + st, len); nm[len] = 0;
            t.type = T_NAME; t.name = nm;
            for (int k = 0; k < 6; k++)
                if (!strcmp(nm, fnames[k])) { t.type = T_FUNC; t.func = k; }
        } else if (strchr("+-*/^()=:", c)) {
            t.type = T_OP; t.op = c; i++;
        } else {
            return 0;
        }
        toks[ntok++] = t;
    }
    toks[ntok].type = T_END;
    return 1;
}

/* ---------------- parser ---------------- */
enum { N_NUM, N_VAR, N_NEG, N_BIN, N_POW, N_FUNC };
typedef struct Node {
    int kind; int op; int func;
    Rat val; char *name;
    struct Node *l, *r;
} Node;

static int perr;

static Node *mknode(int kind) {
    Node *n = aalloc(sizeof(Node));
    memset(n, 0, sizeof *n);
    n->kind = kind;
    return n;
}
static int isop(int c) { return toks[pp].type == T_OP && toks[pp].op == c; }

static Node *parse_expr(void);
static Node *parse_factor(void);

static Node *parse_atom(void) {
    Tok *t = &toks[pp];
    if (t->type == T_NUM) {
        pp++;
        Node *n = mknode(N_NUM); n->val = t->val; return n;
    }
    if (t->type == T_NAME) {
        pp++;
        Node *n = mknode(N_VAR); n->name = t->name; return n;
    }
    if (t->type == T_FUNC) {
        int fn = t->func;
        pp++;
        if (!isop('(')) { perr = 1; return NULL; }
        pp++;
        Node *e = parse_expr();
        if (perr) return NULL;
        if (!isop(')')) { perr = 1; return NULL; }
        pp++;
        Node *n = mknode(N_FUNC); n->func = fn; n->l = e; return n;
    }
    if (isop('(')) {
        pp++;
        Node *e = parse_expr();
        if (perr) return NULL;
        if (!isop(')')) { perr = 1; return NULL; }
        pp++;
        return e;
    }
    perr = 1;
    return NULL;
}
static Node *parse_power(void) {
    Node *a = parse_atom();
    if (perr) return NULL;
    if (isop('^')) {
        pp++;
        Node *e = parse_factor();
        if (perr) return NULL;
        Node *n = mknode(N_POW); n->l = a; n->r = e; return n;
    }
    return a;
}
static Node *parse_factor(void) {
    if (isop('-')) {
        pp++;
        Node *a = parse_factor();
        if (perr) return NULL;
        Node *n = mknode(N_NEG); n->l = a; return n;
    }
    return parse_power();
}
static Node *parse_term(void) {
    Node *l = parse_factor();
    if (perr) return NULL;
    while (isop('*') || isop('/')) {
        int op = toks[pp].op;
        pp++;
        Node *r = parse_factor();
        if (perr) return NULL;
        Node *n = mknode(N_BIN); n->op = op; n->l = l; n->r = r; l = n;
    }
    return l;
}
static Node *parse_expr(void) {
    Node *l = parse_term();
    if (perr) return NULL;
    while (isop('+') || isop('-')) {
        int op = toks[pp].op;
        pp++;
        Node *r = parse_term();
        if (perr) return NULL;
        Node *n = mknode(N_BIN); n->op = op; n->l = l; n->r = r; l = n;
    }
    return l;
}

/* ---------------- variables ---------------- */
typedef struct Var { char *name; Rat val; struct Var *next; } Var;
static Var *vars = NULL;

static Var *findvar(const char *nm) {
    for (Var *v = vars; v; v = v->next)
        if (!strcmp(v->name, nm)) return v;
    return NULL;
}
static Big pbig(Big x) {
    Big r;
    r.neg = x.neg; r.n = x.n;
    r.d = malloc(sizeof(u32) * (x.n ? x.n : 1));
    if (x.n) memcpy(r.d, x.d, sizeof(u32) * x.n);
    return r;
}
static void setvar(const char *nm, Rat val) {
    Var *v = findvar(nm);
    if (!v) {
        v = malloc(sizeof *v);
        v->name = malloc(strlen(nm) + 1);
        strcpy(v->name, nm);
        v->next = vars; vars = v;
    }
    v->val.p = pbig(val.p);
    v->val.q = pbig(val.q);
}

/* ---------------- evaluation ---------------- */
static int eerr;
static char emsg[300];
static void eset(const char *m) {
    if (!eerr) { eerr = 1; snprintf(emsg, sizeof emsg, "%s", m); }
}
static Rat rzero(void) {
    Rat r; r.p = bmk(0); r.q = bfromu64(1); return r;
}

static Rat ev(Node *n) {
    switch (n->kind) {
    case N_NUM:
        return n->val;
    case N_VAR: {
        Var *v = findvar(n->name);
        if (!v) {
            char buf[280];
            snprintf(buf, sizeof buf, "undefined variable %s", n->name);
            eset(buf);
            return rzero();
        }
        return v->val;
    }
    case N_NEG: {
        Rat a = ev(n->l);
        if (eerr) return a;
        a.p = bneg(a.p);
        return a;
    }
    case N_BIN: {
        Rat a = ev(n->l);
        if (eerr) return a;
        Rat b = ev(n->r);
        if (eerr) return b;
        switch (n->op) {
        case '+': return rat_add(a, b);
        case '-': b.p = bneg(b.p); return rat_add(a, b);
        case '*': return rat_mul(a, b);
        default:
            if (b.p.n == 0) { eset("division by zero"); return a; }
            return rat_mul(a, rat_inv(b));
        }
    }
    case N_POW: {
        Rat a = ev(n->l);
        if (eerr) return a;
        Rat b = ev(n->r);
        if (eerr) return b;
        if (!(b.q.n == 1 && b.q.d[0] == 1)) { eset("non-integer exponent"); return a; }
        if (b.p.n > 1 || (b.p.n == 1 && b.p.d[0] > 1000)) { eset("exponent too large"); return a; }
        long e = b.p.n ? (long)b.p.d[0] : 0;
        if (b.p.neg) e = -e;
        if (e < 0 && a.p.n == 0) { eset("division by zero"); return a; }
        return rat_pow(a, e);
    }
    case N_FUNC: {
        Rat a = ev(n->l);
        if (eerr) return a;
        switch (n->func) {
        case 0: return rat_floor(a);
        case 1: return rat_ceil(a);
        case 2: return rat_round(a);
        case 3: a.p = babs(a.p); return a;
        case 4: return mkint(a.p);
        default: return mkint(a.q);
        }
    }
    }
    return rzero();
}

/* ---------------- output ---------------- */
static void print_rat(Rat r) {
    char *ps = to_dec(&r.p);
    int neg = r.p.neg && r.p.n > 0;
    if (r.q.n == 1 && r.q.d[0] == 1) {
        printf("%s%s\n", neg ? "-" : "", ps);
    } else {
        char *qs = to_dec(&r.q);
        printf("%s%s/%s\n", neg ? "-" : "", ps, qs);
    }
}

static void print_places(Rat r, int K) {
    Big p = babs(r.p);
    Big ten = bfromu64(10);
    Big sc = mpow(&ten, K);
    Big M = mmul(&p, &sc);
    Big M2 = madd(&M, &M);
    Big num = madd(&M2, &r.q);
    Big den = madd(&r.q, &r.q);
    Big N, rem;
    mdivmod(&num, &den, &N, &rem);
    char *s = to_dec(&N);
    int L = (int)strlen(s);
    char *t = s;
    int T = L;
    if (K > 0 && L < K + 1) {
        t = aalloc(K + 4);
        int z = K + 1 - L;
        memset(t, '0', z);
        memcpy(t + z, s, L);
        t[z + L] = 0;
        T = z + L;
    }
    int neg = r.p.neg && N.n > 0;
    if (K == 0) printf("%s%s\n", neg ? "-" : "", t);
    else printf("%s%.*s.%s\n", neg ? "-" : "", T - K, t, t + T - K);
}

static void process(const char *line) {
    int blank = 1;
    for (const char *c = line; *c; c++)
        if (*c != ' ' && *c != '\t') { blank = 0; break; }
    if (blank) return;
    if (!tokenize(line)) { puts("ERROR syntax"); return; }

    pp = 0; perr = 0;
    int assign = 0;
    char *target = NULL;
    if (toks[0].type == T_NAME && toks[1].type == T_OP && toks[1].op == '=') {
        assign = 1; target = toks[0].name; pp = 2;
    }
    Node *e = parse_expr();
    int places = -1;
    if (!perr && !assign && isop(':')) {
        pp++;
        if (toks[pp].type == T_NUM && !toks[pp].hasdot && toks[pp].ival <= 100) {
            places = (int)toks[pp].ival;
            pp++;
        } else {
            perr = 1;
        }
    }
    if (!perr && toks[pp].type != T_END) perr = 1;
    if (perr || !e) { puts("ERROR syntax"); return; }

    eerr = 0;
    Rat v = ev(e);
    if (eerr) { printf("ERROR %s\n", emsg); return; }
    if (assign) setvar(target, v);
    if (places >= 0) print_places(v, places);
    else print_rat(v);
}

int main(void) {
    static char line[8200];
    while (fgets(line, sizeof line, stdin)) {
        size_t L = strlen(line);
        while (L > 0 && (line[L - 1] == '\n' || line[L - 1] == '\r')) line[--L] = 0;
        arena_reset();
        process(line);
    }
    return 0;
}
```