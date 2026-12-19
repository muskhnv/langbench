#define _POSIX_C_SOURCE 200809L
// Full-match regex: recursive-descent parser, Thompson NFA, then a DFS over (state, position)
// pairs with a visited table, so each pair is explored once: O(states * length) per subject.
// Run with argument "naive" to disable the visited table (plain backtracking, exponential).
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { N_SET, N_CAT, N_ALT, N_REP };
typedef struct Node {
    int kind;
    unsigned char set[128];
    struct Node **kids; int nk;
    struct Node *sub; int lo, hi; // hi=-1 : infinity
} Node;

static const char *P; static int PI, PL; static int bad;

static Node *mk(int kind) { Node *n = calloc(1, sizeof(Node)); n->kind = kind; return n; }
static void push(Node *p, Node *c) { p->kids = realloc(p->kids, sizeof(Node*) * (p->nk + 1)); p->kids[p->nk++] = c; }
static int isesc(int c) { return c && strchr("\\.[]()|*+?{}^-", c) != NULL; }

static Node *p_alt(void);

static int p_num(void) {
    if (PI >= PL || P[PI] < '0' || P[PI] > '9') { bad = 1; return 0; }
    long v = 0;
    while (PI < PL && P[PI] >= '0' && P[PI] <= '9') { v = v * 10 + (P[PI] - '0'); if (v > 1000) v = 1000; PI++; }
    if (v > 100) bad = 1;
    return (int)v;
}

// one class character (possibly escaped); returns -1 on error
static int p_cchar(void) {
    if (PI >= PL) { bad = 1; return -1; }
    int c = (unsigned char)P[PI++];
    if (c == '\\') {
        if (PI >= PL || !isesc(P[PI])) { bad = 1; return -1; }
        return (unsigned char)P[PI++];
    }
    return c;
}

static Node *p_class(void) {
    Node *n = mk(N_SET);
    int neg = 0, cnt = 0;
    if (PI < PL && P[PI] == '^') { neg = 1; PI++; }
    for (;;) {
        if (bad) return n;
        if (PI >= PL) { bad = 1; return n; }
        if (P[PI] == ']') { PI++; break; }
        int a = p_cchar(); if (bad) return n;
        if (PI + 1 < PL && P[PI] == '-' && P[PI + 1] != ']') {
            PI++;
            int b = p_cchar(); if (bad) return n;
            if (a > b) { bad = 1; return n; }
            for (int x = a; x <= b; x++) n->set[x] = 1;
        } else n->set[a] = 1;
        cnt++;
    }
    if (cnt == 0) { bad = 1; return n; }
    if (neg) for (int x = 32; x < 127; x++) n->set[x] = !n->set[x];
    return n;
}

static Node *p_atom(void) {
    int c = P[PI];
    if (strchr("*+?{}]", c)) { bad = 1; return NULL; }
    PI++;
    if (c == '(') {
        Node *n = p_alt();
        if (bad) return n;
        if (PI >= PL || P[PI] != ')') { bad = 1; return n; }
        PI++;
        return n;
    }
    if (c == '[') return p_class();
    Node *n = mk(N_SET);
    if (c == '.') { for (int x = 32; x < 127; x++) n->set[x] = 1; return n; }
    if (c == '\\') {
        if (PI >= PL || !isesc(P[PI])) { bad = 1; return n; }
        c = (unsigned char)P[PI++];
    }
    n->set[c] = 1;
    return n;
}

static Node *p_piece(void) {
    Node *n = p_atom();
    while (!bad && PI < PL && strchr("*+?{", P[PI])) {
        int c = P[PI++];
        Node *r = mk(N_REP); r->sub = n;
        if (c == '*') { r->lo = 0; r->hi = -1; }
        else if (c == '+') { r->lo = 1; r->hi = -1; }
        else if (c == '?') { r->lo = 0; r->hi = 1; }
        else {
            r->lo = p_num(); if (bad) return r;
            r->hi = r->lo;
            if (PI < PL && P[PI] == ',') {
                PI++;
                if (PI < PL && P[PI] == '}') r->hi = -1;
                else { r->hi = p_num(); if (bad) return r; }
            }
            if (PI >= PL || P[PI] != '}') { bad = 1; return r; }
            PI++;
            if (r->hi >= 0 && r->lo > r->hi) { bad = 1; return r; }
        }
        n = r;
    }
    return n;
}

static Node *p_alt(void) {
    Node *alt = mk(N_ALT);
    for (;;) {
        Node *cat = mk(N_CAT);
        while (!bad && PI < PL && P[PI] != '|' && P[PI] != ')') push(cat, p_piece());
        push(alt, cat);
        if (bad) return alt;
        if (PI < PL && P[PI] == '|') { PI++; continue; }
        return alt;
    }
}

// ---- NFA ----
enum { S_CHAR, S_EPS, S_MATCH };
typedef struct { int kind; const unsigned char *set; int next; int *outs; int no; } St;
static St *S; static int NS, CS;
static int add(int kind) {
    if (NS == CS) { CS = CS ? CS * 2 : 64; S = realloc(S, sizeof(St) * CS); }
    memset(&S[NS], 0, sizeof(St)); S[NS].kind = kind; return NS++;
}
static void addout(int s, int t) { S[s].outs = realloc(S[s].outs, sizeof(int) * (S[s].no + 1)); S[s].outs[S[s].no++] = t; }

static int comp(Node *n, int nxt) {
    switch (n->kind) {
    case N_SET: { int s = add(S_CHAR); S[s].set = n->set; S[s].next = nxt; return s; }
    case N_CAT: for (int i = n->nk - 1; i >= 0; i--) nxt = comp(n->kids[i], nxt); return nxt;
    case N_ALT: {
        if (n->nk == 1) return comp(n->kids[0], nxt);
        int e = add(S_EPS);
        for (int i = 0; i < n->nk; i++) { int t = comp(n->kids[i], nxt); addout(e, t); }
        return e;
    }
    default: {
        int s;
        if (n->hi < 0) { int L = add(S_EPS); int b = comp(n->sub, L); addout(L, b); addout(L, nxt); s = L; }
        else { s = nxt; for (int i = 0; i < n->hi - n->lo; i++) { int b = comp(n->sub, s); int e = add(S_EPS); addout(e, b); addout(e, s); s = e; } }
        for (int i = 0; i < n->lo; i++) s = comp(n->sub, s);
        return s;
    }
    }
}

static const char *SUB; static int SL;
static int *onpath;            // naive: position at which state is on current path (epsilon-cycle guard)
static unsigned char *memo;    // memo: visited (state,pos)

static int naive(int s, int i) {
    St *st = &S[s];
    if (st->kind == S_MATCH) return i == SL;
    if (st->kind == S_CHAR) {
        if (i < SL && st->set[(unsigned char)SUB[i]]) return naive(st->next, i + 1);
        return 0;
    }
    if (onpath[s] == i) return 0;
    int save = onpath[s]; onpath[s] = i;
    int r = 0;
    for (int k = 0; k < st->no && !r; k++) r = naive(st->outs[k], i);
    onpath[s] = save;
    return r;
}

static int memo_run(int start) {
    // iterative DFS over (state,pos)
    size_t W = (size_t)SL + 1;
    memset(memo, 0, (size_t)NS * W);
    static long *stk; static size_t cap;
    if (!cap) { cap = 1 << 16; stk = malloc(sizeof(long) * cap); }
    size_t sp = 0;
    stk[sp++] = (long)start * W;
    memo[(size_t)start * W] = 1;
    while (sp) {
        long v = stk[--sp]; int s = v / W, i = v % W;
        St *st = &S[s];
        if (st->kind == S_MATCH) { if (i == SL) return 1; continue; }
        if (st->kind == S_CHAR) {
            if (i < SL && st->set[(unsigned char)SUB[i]]) {
                size_t u = (size_t)st->next * W + i + 1;
                if (!memo[u]) { memo[u] = 1; if (sp == cap) { cap *= 2; stk = realloc(stk, sizeof(long) * cap); } stk[sp++] = u; }
            }
            continue;
        }
        for (int k = 0; k < st->no; k++) {
            size_t u = (size_t)st->outs[k] * W + i;
            if (!memo[u]) { memo[u] = 1; if (sp == cap) { cap *= 2; stk = realloc(stk, sizeof(long) * cap); } stk[sp++] = u; }
        }
    }
    return 0;
}

static char *readline_(char **buf, size_t *cap) {
    ssize_t n = getline(buf, cap, stdin);
    if (n < 0) return NULL;
    if (n && (*buf)[n - 1] == '\n') (*buf)[n - 1] = 0;
    return *buf;
}

int main(int argc, char **argv) {
    int naive_mode = argc > 1 && !strcmp(argv[1], "naive");
    char *pl = NULL, *line = NULL; size_t pc = 0, lc = 0;
    while (readline_(&pl, &pc)) {
        char *pat = strdup(pl);
        readline_(&line, &lc); int k = atoi(line);
        P = pat; PI = 0; PL = strlen(pat); bad = 0;
        Node *t = p_alt();
        if (!bad && PI != PL) bad = 1;
        int start = 0;
        if (!bad) {
            NS = 0; int m = add(S_MATCH); start = comp(t, m);
            onpath = realloc(onpath, sizeof(int) * NS);
        } else printf("INVALID\n");
        for (int q = 0; q < k; q++) {
            readline_(&line, &lc);
            if (bad) continue;
            SUB = line; SL = strlen(line);
            int r;
            if (naive_mode) { for (int j = 0; j < NS; j++) onpath[j] = -1; r = naive(start, 0); }
            else { memo = realloc(memo, (size_t)NS * (SL + 1)); r = memo_run(start); }
            printf(r ? "YES\n" : "NO\n");
        }
        free(pat);
    }
    return 0;
}
