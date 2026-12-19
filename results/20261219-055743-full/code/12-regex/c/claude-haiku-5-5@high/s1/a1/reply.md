## Approach

The matcher is a position automaton (Glushkov construction), so it needs no epsilon transitions.

1. **Parsing.** A recursive-descent parser follows the grammar. It enforces every validity rule: bad escapes, unbalanced parentheses, malformed or out-of-range `{...}` bounds, empty or unterminated classes, reversed ranges, and quantifiers with nothing to repeat. Any violation longjmps out and the group prints `INVALID`. Nodes come from a static pool that is reset per pattern.

2. **Glushkov construction.** Each literal, escape, dot or class occurrence after rewriting becomes one position. For every subtree the builder computes `nullable`, `first` and `last` bitsets, and adds `follow` edges for concatenation and repetition. Counted repetitions are expanded by building the child once per copy: `X{m,n}` is m copies of X followed by n−m copies of `X?`, and `X{m,}` is m copies followed by `X*`. The number of positions equals the pattern's size, which is at most 1000, so bitsets of 1024 bits suffice.

3. **Matching.** The state is a bitset of positions. The first character takes `first` filtered by that character. Each later character ORs the `follow` rows of the current states and filters by the character. A subject matches if it is empty and the pattern is nullable, or if the final state set intersects `last`. Per-character cost is proportional to the active states times the word count, which fits the stated bound of (size+1)×(k+total length) ≤ 2·10⁶.

4. **Input.** The whole of stdin is read and split into lines, with a trailing `\r` stripped. Each group consumes its pattern line, its count line, and its `k` subject lines. Invalid groups still consume their subject lines.

I checked the parsing and matching logic by hand against the sample; I did not compile or run the program.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <setjmp.h>

#define W 16
#define MAXP 1024

enum { T_SET, T_EMPTY, T_CAT, T_ALT, T_STAR, T_PLUS, T_QUEST, T_REP };

typedef struct Node {
    int type;
    int m, n;
    unsigned char set[32];
    struct Node *c1, *next;
} Node;

static Node pool[16384];
static int pool_n;

static Node *newnode(int type) {
    if (pool_n >= 16384) exit(1);
    Node *x = &pool[pool_n++];
    memset(x, 0, sizeof *x);
    x->type = type;
    return x;
}

static const char ESC[] = "\\.[]()|*+?{}^-";

static int is_esc(int c) {
    return c != 0 && strchr(ESC, c) != NULL;
}

static void setbit(unsigned char *s, int c) {
    s[c >> 3] |= (unsigned char)(1u << (c & 7));
}

static const unsigned char *S;
static int L, P;
static jmp_buf jb;

static void fail(void) { longjmp(jb, 1); }

static void append(Node **head, Node **tail, Node *x) {
    x->next = NULL;
    if (!*head) *head = x;
    else (*tail)->next = x;
    *tail = x;
}

static int parse_num(void) {
    if (P >= L || S[P] < '0' || S[P] > '9') fail();
    int v = 0;
    while (P < L && S[P] >= '0' && S[P] <= '9') {
        v = (v < 100000) ? v * 10 + (S[P] - '0') : v;
        P++;
    }
    return v;
}

static Node *parse_quant(Node *atom) {
    unsigned char c = S[P];
    Node *r;
    if (c == '*') { P++; r = newnode(T_STAR); r->c1 = atom; return r; }
    if (c == '+') { P++; r = newnode(T_PLUS); r->c1 = atom; return r; }
    if (c == '?') { P++; r = newnode(T_QUEST); r->c1 = atom; return r; }
    /* '{' */
    P++;
    int m = parse_num(), n;
    if (P < L && S[P] == '}') {
        P++;
        n = m;
    } else if (P < L && S[P] == ',') {
        P++;
        if (P < L && S[P] == '}') {
            P++;
            n = -1;
        } else {
            n = parse_num();
            if (P < L && S[P] == '}') P++;
            else fail();
        }
    } else {
        fail();
        n = 0;
    }
    if (m > 100 || n > 100 || (n >= 0 && m > n)) fail();
    r = newnode(T_REP);
    r->m = m;
    r->n = n;
    r->c1 = atom;
    return r;
}

static int class_char(void) {
    if (P >= L) fail();
    if (S[P] == '\\') {
        if (P + 1 >= L || !is_esc(S[P + 1])) fail();
        int c = S[P + 1];
        P += 2;
        return c;
    }
    int c = S[P];
    P++;
    return c;
}

static Node *parse_class(void) {
    P++; /* skip '[' */
    int neg = 0;
    if (P < L && S[P] == '^') { neg = 1; P++; }
    Node *x = newnode(T_SET);
    int count = 0;
    for (;;) {
        if (P >= L) fail();
        if (S[P] == ']') {
            if (count == 0) fail();
            P++;
            break;
        }
        int xc = class_char();
        if (P + 1 < L && S[P] == '-' && S[P + 1] != ']') {
            P++;
            int yc = class_char();
            if (yc < xc) fail();
            for (int c = xc; c <= yc; c++) setbit(x->set, c);
        } else {
            setbit(x->set, xc);
        }
        count++;
    }
    if (neg) {
        for (int i = 0; i < 32; i++) x->set[i] = (unsigned char)~x->set[i];
    }
    return x;
}

static Node *parse_regex(int depth);

static Node *parse_atom(int depth) {
    unsigned char c = S[P];
    Node *x;
    if (c == '(') {
        P++;
        Node *sub = parse_regex(depth + 1);
        if (P >= L || S[P] != ')') fail();
        P++;
        return sub;
    }
    if (c == '.') {
        P++;
        x = newnode(T_SET);
        memset(x->set, 0xff, 32);
        return x;
    }
    if (c == '\\') {
        if (P + 1 >= L || !is_esc(S[P + 1])) fail();
        x = newnode(T_SET);
        setbit(x->set, S[P + 1]);
        P += 2;
        return x;
    }
    if (c == '[') return parse_class();
    if (c == '*' || c == '+' || c == '?' || c == '{' || c == '}' || c == ']') fail();
    x = newnode(T_SET);
    setbit(x->set, c);
    P++;
    return x;
}

static Node *parse_branch(int depth) {
    Node *head = NULL, *tail = NULL;
    int cnt = 0;
    while (P < L && S[P] != '|' && S[P] != ')') {
        Node *atom = parse_atom(depth);
        while (P < L && (S[P] == '*' || S[P] == '+' || S[P] == '?' || S[P] == '{'))
            atom = parse_quant(atom);
        append(&head, &tail, atom);
        cnt++;
    }
    if (cnt == 0) return newnode(T_EMPTY);
    if (cnt == 1) return head;
    Node *c = newnode(T_CAT);
    c->c1 = head;
    return c;
}

static Node *parse_regex(int depth) {
    Node *head = NULL, *tail = NULL;
    int cnt = 0;
    for (;;) {
        Node *b = parse_branch(depth);
        append(&head, &tail, b);
        cnt++;
        if (P < L && S[P] == '|') { P++; continue; }
        break;
    }
    if (cnt == 1) return head;
    Node *a = newnode(T_ALT);
    a->c1 = head;
    return a;
}

/* ---------- Glushkov construction ---------- */

typedef struct {
    int nul;
    uint64_t f[W], l[W];
} Info;

static uint64_t follow[MAXP][W];
static unsigned char csets[MAXP][32];
static int npos;

static Info empty_info(void) {
    Info r;
    memset(&r, 0, sizeof r);
    r.nul = 1;
    return r;
}

static void add_follow_from(const uint64_t *lset, const uint64_t *add) {
    for (int w = 0; w < W; w++) {
        uint64_t x = lset[w];
        while (x) {
            int p = w * 64 + __builtin_ctzll(x);
            x &= x - 1;
            for (int k = 0; k < W; k++) follow[p][k] |= add[k];
        }
    }
}

static Info cat(const Info *a, const Info *b) {
    add_follow_from(a->l, b->f);
    Info r;
    memset(&r, 0, sizeof r);
    r.nul = a->nul && b->nul;
    for (int k = 0; k < W; k++) {
        r.f[k] = a->f[k] | (a->nul ? b->f[k] : 0);
        r.l[k] = b->l[k] | (b->nul ? a->l[k] : 0);
    }
    return r;
}

static Info build(const Node *n) {
    Info r;
    memset(&r, 0, sizeof r);
    switch (n->type) {
    case T_SET: {
        int q = npos++;
        memcpy(csets[q], n->set, 32);
        memset(follow[q], 0, sizeof follow[q]);
        r.nul = 0;
        r.f[q >> 6] |= 1ull << (q & 63);
        r.l[q >> 6] |= 1ull << (q & 63);
        return r;
    }
    case T_EMPTY:
        r.nul = 1;
        return r;
    case T_CAT: {
        Info acc = empty_info();
        for (const Node *ch = n->c1; ch; ch = ch->next) {
            Info b = build(ch);
            acc = cat(&acc, &b);
        }
        return acc;
    }
    case T_ALT: {
        for (const Node *ch = n->c1; ch; ch = ch->next) {
            Info b = build(ch);
            r.nul |= b.nul;
            for (int k = 0; k < W; k++) {
                r.f[k] |= b.f[k];
                r.l[k] |= b.l[k];
            }
        }
        return r;
    }
    case T_STAR: {
        Info a = build(n->c1);
        add_follow_from(a.l, a.f);
        a.nul = 1;
        return a;
    }
    case T_PLUS: {
        Info a = build(n->c1);
        add_follow_from(a.l, a.f);
        return a;
    }
    case T_QUEST: {
        Info a = build(n->c1);
        a.nul = 1;
        return a;
    }
    case T_REP: {
        Info acc = empty_info();
        if (n->n == -1) {
            for (int i = 0; i < n->m; i++) {
                Info b = build(n->c1);
                acc = cat(&acc, &b);
            }
            Info a = build(n->c1);
            add_follow_from(a.l, a.f);
            a.nul = 1;
            acc = cat(&acc, &a);
        } else {
            for (int i = 0; i < n->m; i++) {
                Info b = build(n->c1);
                acc = cat(&acc, &b);
            }
            for (int i = 0; i < n->n - n->m; i++) {
                Info a = build(n->c1);
                a.nul = 1;
                acc = cat(&acc, &a);
            }
        }
        return acc;
    }
    }
    return r;
}

/* ---------- matching ---------- */

static inline int incs(int p, unsigned c) {
    return (csets[p][c >> 3] >> (c & 7)) & 1;
}

static void mask_by(uint64_t *x, unsigned c, int nw) {
    for (int w = 0; w < nw; w++) {
        uint64_t v = x[w], keep = 0;
        while (v) {
            int b = __builtin_ctzll(v);
            v &= v - 1;
            int p = w * 64 + b;
            if (incs(p, c)) keep |= 1ull << b;
        }
        x[w] = keep;
    }
}

static int do_match(const unsigned char *s, int n, const Info *root, int nw) {
    if (n == 0) return root->nul;
    uint64_t cur[W], nxt[W];
    memset(cur, 0, sizeof cur);
    for (int w = 0; w < nw; w++) cur[w] = root->f[w];
    mask_by(cur, s[0], nw);
    for (int i = 1; i < n; i++) {
        int any = 0;
        for (int w = 0; w < nw; w++) if (cur[w]) any = 1;
        if (!any) return 0;
        memset(nxt, 0, sizeof nxt);
        for (int w = 0; w < nw; w++) {
            uint64_t x = cur[w];
            while (x) {
                int p = w * 64 + __builtin_ctzll(x);
                x &= x - 1;
                for (int k = 0; k < nw; k++) nxt[k] |= follow[p][k];
            }
        }
        mask_by(nxt, s[i], nw);
        memcpy(cur, nxt, sizeof cur);
    }
    for (int w = 0; w < nw; w++) if (cur[w] & root->l[w]) return 1;
    return 0;
}

/* ---------- input ---------- */

static void nextline(const char *buf, size_t total, size_t *idx, const char **s, size_t *l) {
    if (*idx >= total) {
        *s = buf + total;
        *l = 0;
        return;
    }
    size_t i = *idx;
    size_t e = i;
    while (e < total && buf[e] != '\n') e++;
    size_t len = e - i;
    if (len > 0 && buf[e - 1] == '\r') len--;
    *s = buf + i;
    *l = len;
    *idx = (e < total) ? e + 1 : total;
}

static Node *g_root;
static int g_ok;

int main(void) {
    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;
    for (;;) {
        if (len == cap) {
            cap *= 2;
            buf = realloc(buf, cap);
            if (!buf) return 1;
        }
        size_t r = fread(buf + len, 1, cap - len, stdin);
        if (r == 0) break;
        len += r;
    }
    size_t total = len, idx = 0;

    while (idx < total) {
        const char *ps;
        size_t pl;
        nextline(buf, total, &idx, &ps, &pl);
        const char *ks;
        size_t kl;
        nextline(buf, total, &idx, &ks, &kl);
        long k = 0;
        for (size_t i = 0; i < kl; i++)
            if (ks[i] >= '0' && ks[i] <= '9') k = k * 10 + (ks[i] - '0');

        S = (const unsigned char *)ps;
        L = (int)pl;
        P = 0;
        pool_n = 0;
        g_ok = 0;
        if (setjmp(jb) == 0) {
            g_root = parse_regex(0);
            if (P < L) fail();
            g_ok = 1;
        }
        if (!g_ok) {
            puts("INVALID");
            for (long j = 0; j < k; j++) {
                const char *ss;
                size_t sl;
                nextline(buf, total, &idx, &ss, &sl);
            }
        } else {
            npos = 0;
            Info info = build(g_root);
            int nw = (npos + 63) / 64;
            for (long j = 0; j < k; j++) {
                const char *ss;
                size_t sl;
                nextline(buf, total, &idx, &ss, &sl);
                int ans = do_match((const unsigned char *)ss, (int)sl, &info, nw);
                puts(ans ? "YES" : "NO");
            }
        }
    }
    free(buf);
    return 0;
}
```