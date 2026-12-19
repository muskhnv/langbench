## Approach

**Parsing.** A recursive-descent parser builds an AST and rejects invalid patterns on the fly. It covers the grammar, the class rules (`^`, `]`, `-` ranges, escapes), bounds of at most 100 with `m <= n`, and stray special characters. `{` must form a complete quantifier, and `m`/`n` are capped while reading digits to avoid overflow.

**Matching.** Each valid pattern is compiled into a Glushkov position automaton, which avoids epsilon transitions:

- Each atom (literal, escape, `.`, or class) is a position with a 256-bit character set.
- Each node yields `nullable`, `first` and `last` position bitsets. Concatenation, star, plus and optional add `last × first` follow edges.
- `X{m,n}` is expanded by rebuilding the child: `m` mandatory copies, then `n-m` optional copies. `X{m,}` gets `m` copies followed by a star copy. The position count matches the problem's size definition, so it stays at most 1000.

Simulation keeps a bitset `C` of candidate positions. For each subject character, the active positions that accept it form `S`, and `C` becomes the union of their follow sets. The subject matches if it is empty (and the pattern is nullable), or if `S` after the last character meets `last`. Per character the cost is about `O(size × words)`, which fits the stated bound.

**Memory.** Parse nodes and bitsets come from a chunk arena that is reset after each group.

I checked the logic by hand against the sample (for example `a+?`, the empty pattern, `[^a-c]x{2,3}`, and `(a` as INVALID). I did not compile or run the program.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

/* ---------- arena ---------- */
typedef struct Chunk { struct Chunk *next; size_t cap, used; unsigned char data[]; } Chunk;
static Chunk *chunks = NULL;

static void *aalloc(size_t n) {
    n = (n + 15) & ~(size_t)15;
    if (!chunks || chunks->used + n > chunks->cap) {
        size_t cap = n > ((size_t)1 << 16) ? n : ((size_t)1 << 16);
        Chunk *c = malloc(sizeof(Chunk) + cap);
        if (!c) exit(1);
        c->next = chunks; c->cap = cap; c->used = 0;
        chunks = c;
    }
    void *p = chunks->data + chunks->used;
    chunks->used += n;
    memset(p, 0, n);
    return p;
}
static void areset(void) {
    while (chunks) { Chunk *n = chunks->next; free(chunks); chunks = n; }
}

/* ---------- AST ---------- */
enum { T_EMPTY, T_ATOM, T_CAT, T_ALT, T_STAR, T_PLUS, T_OPT, T_REP };
typedef struct Node {
    int type; int nch; struct Node **ch; int min, max;
    uint64_t bits[4];
} Node;

static Node *mknode(int type) {
    Node *n = aalloc(sizeof(Node));
    n->type = type;
    return n;
}
static Node *mklist(int type, Node **arr, int cnt) {
    Node *n = mknode(type);
    n->nch = cnt;
    n->ch = aalloc(sizeof(Node*) * cnt);
    memcpy(n->ch, arr, sizeof(Node*) * cnt);
    return n;
}
static Node *mkunary(int type, Node *c) {
    Node *n = mknode(type);
    n->nch = 1;
    n->ch = aalloc(sizeof(Node*));
    n->ch[0] = c;
    return n;
}
static Node *litnode(int c) {
    Node *n = mknode(T_ATOM);
    n->bits[c >> 6] |= 1ull << (c & 63);
    return n;
}

/* ---------- parser ---------- */
static const char *pcs;
static int plen_, pp;

static int isesc(int c) {
    return c > 0 && strchr("\\.[]()|*+?{}^-", c) != NULL;
}

static Node *parse_regex(void);

static int parse_num(int *v) {
    if (pp >= plen_ || !(pcs[pp] >= '0' && pcs[pp] <= '9')) return 0;
    long x = 0;
    while (pp < plen_ && pcs[pp] >= '0' && pcs[pp] <= '9') {
        if (x < 100000) x = x * 10 + (pcs[pp] - '0');
        pp++;
    }
    *v = (int)x;
    return 1;
}

/* after '{' consumed */
static int parse_bound(int *mn, int *mx) {
    int m, n;
    if (!parse_num(&m)) return 0;
    if (pp < plen_ && pcs[pp] == '}') {
        pp++;
        if (m > 100) return 0;
        *mn = m; *mx = m; return 1;
    }
    if (pp >= plen_ || pcs[pp] != ',') return 0;
    pp++;
    if (pp < plen_ && pcs[pp] == '}') {
        pp++;
        if (m > 100) return 0;
        *mn = m; *mx = -1; return 1;
    }
    if (!parse_num(&n)) return 0;
    if (pp >= plen_ || pcs[pp] != '}') return 0;
    pp++;
    if (m > 100 || n > 100 || m > n) return 0;
    *mn = m; *mx = n;
    return 1;
}

static int class_char(int *x) {
    if (pp >= plen_) return 0;
    if (pcs[pp] == '\\') {
        if (pp + 1 >= plen_ || !isesc((unsigned char)pcs[pp + 1])) return 0;
        *x = (unsigned char)pcs[pp + 1];
        pp += 2;
        return 1;
    }
    if (pcs[pp] == ']') return 0;
    *x = (unsigned char)pcs[pp];
    pp++;
    return 1;
}

static Node *parse_class(void) {
    pp++; /* skip '[' */
    int neg = 0;
    if (pp < plen_ && pcs[pp] == '^') { neg = 1; pp++; }
    uint64_t bits[4] = {0, 0, 0, 0};
    int cnt = 0;
    for (;;) {
        if (pp >= plen_) return NULL;
        if (pcs[pp] == ']') { pp++; break; }
        int x, y;
        if (!class_char(&x)) return NULL;
        if (pp < plen_ && pcs[pp] == '-') {
            if (pp + 1 >= plen_) return NULL;
            if (pcs[pp + 1] != ']') {
                pp++;
                if (!class_char(&y)) return NULL;
                if (x > y) return NULL;
                for (int c = x; c <= y; c++) bits[c >> 6] |= 1ull << (c & 63);
                cnt++;
                continue;
            }
        }
        bits[x >> 6] |= 1ull << (x & 63);
        cnt++;
    }
    if (cnt == 0) return NULL;
    if (neg) for (int i = 0; i < 4; i++) bits[i] = ~bits[i];
    Node *n = mknode(T_ATOM);
    memcpy(n->bits, bits, sizeof(bits));
    return n;
}

static Node *parse_atom(void) {
    char c = pcs[pp];
    switch (c) {
    case '(': {
        pp++;
        Node *r = parse_regex();
        if (!r) return NULL;
        if (pp >= plen_ || pcs[pp] != ')') return NULL;
        pp++;
        return r;
    }
    case '.': {
        pp++;
        Node *n = mknode(T_ATOM);
        for (int i = 0; i < 4; i++) n->bits[i] = ~0ull;
        return n;
    }
    case '\\': {
        if (pp + 1 >= plen_ || !isesc((unsigned char)pcs[pp + 1])) return NULL;
        int e = (unsigned char)pcs[pp + 1];
        pp += 2;
        return litnode(e);
    }
    case '[':
        return parse_class();
    case '*': case '+': case '?': case '{': case '}': case ']': case ')': case '|':
        return NULL;
    default:
        pp++;
        return litnode((unsigned char)c);
    }
}

static Node *parse_piece(void) {
    Node *a = parse_atom();
    if (!a) return NULL;
    while (pp < plen_) {
        char c = pcs[pp];
        if (c == '*' || c == '+' || c == '?') {
            pp++;
            a = mkunary(c == '*' ? T_STAR : (c == '+' ? T_PLUS : T_OPT), a);
        } else if (c == '{') {
            pp++;
            int mn, mx;
            if (!parse_bound(&mn, &mx)) return NULL;
            a = mkunary(T_REP, a);
            a->min = mn; a->max = mx;
        } else break;
    }
    return a;
}

static Node *parse_branch(void) {
    Node *items[512];
    int n = 0;
    while (pp < plen_ && pcs[pp] != '|' && pcs[pp] != ')') {
        Node *p = parse_piece();
        if (!p) return NULL;
        items[n++] = p;
    }
    if (n == 0) return mknode(T_EMPTY);
    if (n == 1) return items[0];
    return mklist(T_CAT, items, n);
}

static Node *parse_regex(void) {
    Node *alts[512];
    int na = 0;
    Node *b = parse_branch();
    if (!b) return NULL;
    alts[na++] = b;
    while (pp < plen_ && pcs[pp] == '|') {
        pp++;
        b = parse_branch();
        if (!b) return NULL;
        alts[na++] = b;
    }
    if (na == 1) return alts[0];
    return mklist(T_ALT, alts, na);
}

/* ---------- Glushkov construction ---------- */
static int W;
static uint64_t *follow_;
static uint64_t *posbits;
static int next_pos;

typedef struct { int nul; uint64_t *first, *last; } Info;

static uint64_t *newset(void) { return aalloc(sizeof(uint64_t) * W); }

static void add_follow(const uint64_t *from, const uint64_t *to) {
    for (int w = 0; w < W; w++) {
        uint64_t x = from[w];
        while (x) {
            int b = __builtin_ctzll(x);
            x &= x - 1;
            int p = w * 64 + b;
            uint64_t *f = follow_ + (size_t)p * W;
            for (int k = 0; k < W; k++) f[k] |= to[k];
        }
    }
}

static void concat_into(Info *acc, Info b) {
    add_follow(acc->last, b.first);
    uint64_t *nf = newset(), *nl = newset();
    for (int k = 0; k < W; k++) {
        nf[k] = acc->first[k] | (acc->nul ? b.first[k] : 0);
        nl[k] = b.last[k] | (b.nul ? acc->last[k] : 0);
    }
    acc->first = nf;
    acc->last = nl;
    acc->nul = acc->nul && b.nul;
}

static Info build(Node *n) {
    Info r;
    switch (n->type) {
    case T_EMPTY:
        r.nul = 1; r.first = newset(); r.last = newset();
        return r;
    case T_ATOM: {
        int p = next_pos++;
        memcpy(posbits + (size_t)p * 4, n->bits, sizeof(n->bits));
        r.nul = 0; r.first = newset(); r.last = newset();
        r.first[p >> 6] |= 1ull << (p & 63);
        r.last[p >> 6] |= 1ull << (p & 63);
        return r;
    }
    case T_ALT: {
        r.nul = 0; r.first = newset(); r.last = newset();
        for (int i = 0; i < n->nch; i++) {
            Info b = build(n->ch[i]);
            r.nul |= b.nul;
            for (int k = 0; k < W; k++) {
                r.first[k] |= b.first[k];
                r.last[k] |= b.last[k];
            }
        }
        return r;
    }
    case T_CAT: {
        Info acc;
        acc.nul = 1; acc.first = newset(); acc.last = newset();
        for (int i = 0; i < n->nch; i++) {
            Info b = build(n->ch[i]);
            concat_into(&acc, b);
        }
        return acc;
    }
    case T_STAR: case T_PLUS: case T_OPT: {
        Info b = build(n->ch[0]);
        if (n->type != T_OPT) add_follow(b.last, b.first);
        if (n->type == T_STAR || n->type == T_OPT) b.nul = 1;
        return b;
    }
    default: { /* T_REP */
        Info acc;
        acc.nul = 1; acc.first = newset(); acc.last = newset();
        for (int i = 0; i < n->min; i++) {
            Info b = build(n->ch[0]);
            concat_into(&acc, b);
        }
        if (n->max < 0) {
            Info b = build(n->ch[0]);
            add_follow(b.last, b.first);
            b.nul = 1;
            concat_into(&acc, b);
        } else {
            for (int i = 0; i < n->max - n->min; i++) {
                Info b = build(n->ch[0]);
                b.nul = 1;
                concat_into(&acc, b);
            }
        }
        return acc;
    }
    }
}

static long long countPos(Node *n) {
    switch (n->type) {
    case T_EMPTY: return 0;
    case T_ATOM: return 1;
    case T_CAT: case T_ALT: {
        long long s = 0;
        for (int i = 0; i < n->nch; i++) s += countPos(n->ch[i]);
        return s;
    }
    case T_STAR: case T_PLUS: case T_OPT:
        return countPos(n->ch[0]);
    default: {
        long long c = countPos(n->ch[0]);
        long long copies = n->max < 0 ? n->min + 1 : n->max;
        return c * copies;
    }
    }
}

/* ---------- matching ---------- */
static uint64_t *Fst, *Lst;
static int Nul;
static uint64_t *Cc, *Cn_, *Ss;

static int match_subject(const char *s, int n) {
    if (n == 0) return Nul;
    memcpy(Cc, Fst, sizeof(uint64_t) * W);
    for (int i = 0; i < n; i++) {
        int any = 0;
        for (int w = 0; w < W; w++) if (Cc[w]) { any = 1; break; }
        if (!any) return 0;
        unsigned c = (unsigned char)s[i];
        memset(Ss, 0, sizeof(uint64_t) * W);
        for (int w = 0; w < W; w++) {
            uint64_t x = Cc[w];
            while (x) {
                int b = __builtin_ctzll(x);
                x &= x - 1;
                int p = w * 64 + b;
                if ((posbits[(size_t)p * 4 + (c >> 6)] >> (c & 63)) & 1) Ss[w] |= 1ull << b;
            }
        }
        memset(Cn_, 0, sizeof(uint64_t) * W);
        for (int w = 0; w < W; w++) {
            uint64_t x = Ss[w];
            while (x) {
                int b = __builtin_ctzll(x);
                x &= x - 1;
                int p = w * 64 + b;
                uint64_t *f = follow_ + (size_t)p * W;
                for (int k = 0; k < W; k++) Cn_[k] |= f[k];
            }
        }
        uint64_t *t = Cc; Cc = Cn_; Cn_ = t;
    }
    for (int w = 0; w < W; w++) if (Ss[w] & Lst[w]) return 1;
    return 0;
}

/* ---------- input ---------- */
static void nextline(const char *buf, size_t len, size_t *pos, const char **out, size_t *outlen) {
    size_t s = *pos;
    const char *nl = (s < len) ? memchr(buf + s, '\n', len - s) : NULL;
    size_t e = nl ? (size_t)(nl - buf) : len;
    size_t l = e - s;
    if (l > 0 && buf[s + l - 1] == '\r') l--;
    *out = buf + s;
    *outlen = l;
    *pos = nl ? e + 1 : len;
}

int main(void) {
    size_t cap = (size_t)1 << 22, len = 0;
    char *buf = malloc(cap + 1);
    if (!buf) return 1;
    size_t r;
    while ((r = fread(buf + len, 1, cap - len, stdin)) > 0) {
        len += r;
        if (len == cap) {
            cap *= 2;
            buf = realloc(buf, cap + 1);
            if (!buf) return 1;
        }
    }
    buf[len] = 0;

    size_t pos = 0;
    while (pos < len) {
        const char *pat; size_t patlen;
        nextline(buf, len, &pos, &pat, &patlen);
        const char *kl; size_t kll;
        nextline(buf, len, &pos, &kl, &kll);
        long k = 0;
        for (size_t i = 0; i < kll; i++)
            if (kl[i] >= '0' && kl[i] <= '9') k = k * 10 + (kl[i] - '0');

        pcs = pat; plen_ = (int)patlen; pp = 0;
        Node *root = parse_regex();
        int valid = (root != NULL) && (pp == plen_);

        if (!valid) {
            fputs("INVALID\n", stdout);
            for (long j = 0; j < k; j++) {
                const char *sp; size_t sl;
                nextline(buf, len, &pos, &sp, &sl);
            }
            areset();
            continue;
        }

        long long P = countPos(root);
        W = (int)((P + 63) / 64);
        if (W == 0) W = 1;
        size_t pe = P > 0 ? (size_t)P : 1;
        follow_ = aalloc(sizeof(uint64_t) * (size_t)W * pe);
        posbits = aalloc(sizeof(uint64_t) * 4 * pe);
        next_pos = 0;
        Info info = build(root);
        Fst = info.first;
        Lst = info.last;
        Nul = info.nul;
        Cc = newset();
        Cn_ = newset();
        Ss = newset();

        for (long j = 0; j < k; j++) {
            const char *sp; size_t sl;
            nextline(buf, len, &pos, &sp, &sl);
            fputs(match_subject(sp, (int)sl) ? "YES\n" : "NO\n", stdout);
        }
        areset();
    }
    return 0;
}
```