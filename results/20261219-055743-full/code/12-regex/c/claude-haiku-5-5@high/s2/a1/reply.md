## Approach

1. **Parse** each pattern with a recursive-descent parser that follows the grammar. Errors longjmp out and produce `INVALID`. Each atom becomes a 256-bit character set, so literals, escapes, dots and classes share one node type. Classes handle `^`, `]`, escapes and ranges as specified.
2. **Simplify** during parsing. Stacked quantifiers that collapse to a single quantifier (for example `X**`, `X+?`, `X??`) are merged, which keeps the NFA small.
3. **Mark empty-only subtrees** (subtrees that match only the empty string). Groups like `(){100}` then compile to nothing, so they add no NFA states.
4. **Compile to a Thompson NFA** by building backwards from the accept state. Bounded repeats are expanded into copies of the child; stars use a split state with a back-edge. Alternation deduplicates empty-only branches.
5. **Simulate the NFA** over each subject with a set of active consuming states. Each step builds the next set via an epsilon closure that uses generation marks, so each state is visited at most once per character. An empty active set means `NO` early. The subject matches if the accept state is in the final set.

Every subject line is read even when its pattern is invalid, so the line alignment stays correct.

I have not compiled or run this code; the trace-through of the sample (`a+?`, `[^a-c]x{2,3}`, the empty pattern, and the invalid cases) matches the expected output.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <setjmp.h>

enum { P_SET, P_EMPTY, P_CAT, P_ALT, P_REP };

typedef struct {
    int type;
    int first, next;
    int mn, mx;
    int emp;
    uint64_t b[4];
} PNode;

static PNode *pn = NULL;
static int npn = 0, cpn = 0;

static int newp(int type) {
    if (npn == cpn) {
        cpn = cpn ? cpn * 2 : 256;
        pn = realloc(pn, sizeof(PNode) * (size_t)cpn);
        if (!pn) exit(1);
    }
    PNode *p = &pn[npn];
    memset(p, 0, sizeof *p);
    p->type = type;
    p->first = -1;
    p->next = -1;
    return npn++;
}

static int newrep(int a, int mn, int mx) {
    int r = newp(P_REP);
    pn[r].first = a;
    pn[r].mn = mn;
    pn[r].mx = mx;
    return r;
}

static int mkrep(int a, int mn, int mx) {
    if (pn[a].type == P_REP) {
        int cmn = pn[a].mn, cmx = pn[a].mx, y = pn[a].first;
        if (cmn == 0 && cmx == -1 && mx != 0) return a;
        if (mn == 0 && mx == -1 && cmn <= 1 && (cmx == 1 || cmx == -1)) return newrep(y, 0, -1);
        if (mn == 0 && mx == 1 && cmn == 0 && cmx == 1) return a;
        if (mn == 1 && mx == -1 && cmn == 1 && cmx == -1) return a;
    }
    return newrep(a, mn, mx);
}

static const char *S;
static int L, P;
static jmp_buf jb;
static int root;

static void fail(void) { longjmp(jb, 1); }

static int isesc(int c) {
    return c != 0 && strchr("\\.[]()|*+?{}^-", c) != NULL;
}

static void setbit(uint64_t *b, int c) {
    b[c >> 6] |= 1ULL << (c & 63);
}

static int parse_regex(void);

static int parse_num(void) {
    if (P >= L || !(S[P] >= '0' && S[P] <= '9')) fail();
    int v = 0;
    while (P < L && S[P] >= '0' && S[P] <= '9') {
        v = v * 10 + (S[P] - '0');
        if (v > 100000) v = 100000;
        P++;
    }
    return v;
}

static int class_char(void) {
    if (P >= L) fail();
    int c = (unsigned char)S[P];
    if (c == '\\') {
        P++;
        if (P >= L || !isesc((unsigned char)S[P])) fail();
        c = (unsigned char)S[P];
    }
    P++;
    return c;
}

static int parse_class(void) {
    int n = newp(P_SET);
    uint64_t b[4] = {0, 0, 0, 0};
    int neg = 0, cnt = 0;
    if (P < L && S[P] == '^') { neg = 1; P++; }
    for (;;) {
        if (P >= L) fail();
        if (S[P] == ']') {
            if (cnt == 0) fail();
            P++;
            break;
        }
        int x = class_char();
        if (P + 1 < L && S[P] == '-' && S[P + 1] != ']') {
            P++;
            int y = class_char();
            if (x > y) fail();
            for (int c = x; c <= y; c++) setbit(b, c);
        } else {
            setbit(b, x);
        }
        cnt++;
    }
    if (neg)
        for (int i = 0; i < 4; i++) b[i] = ~b[i];
    for (int i = 0; i < 4; i++) pn[n].b[i] = b[i];
    return n;
}

static int parse_atom(void) {
    char c = S[P];
    if (c == '(') {
        P++;
        int r = parse_regex();
        if (P >= L || S[P] != ')') fail();
        P++;
        return r;
    }
    if (c == '.') {
        P++;
        int n = newp(P_SET);
        for (int i = 0; i < 4; i++) pn[n].b[i] = ~0ULL;
        return n;
    }
    if (c == '\\') {
        P++;
        if (P >= L || !isesc((unsigned char)S[P])) fail();
        int n = newp(P_SET);
        setbit(pn[n].b, (unsigned char)S[P]);
        P++;
        return n;
    }
    if (c == '[') {
        P++;
        return parse_class();
    }
    if (c == ']' || c == '{' || c == '}' || c == '*' || c == '+' || c == '?') fail();
    int n = newp(P_SET);
    setbit(pn[n].b, (unsigned char)c);
    P++;
    return n;
}

static int parse_piece(void) {
    int a = parse_atom();
    while (P < L) {
        char c = S[P];
        int mn = 0, mx = 0;
        if (c == '*') { mn = 0; mx = -1; P++; }
        else if (c == '+') { mn = 1; mx = -1; P++; }
        else if (c == '?') { mn = 0; mx = 1; P++; }
        else if (c == '{') {
            P++;
            mn = parse_num();
            if (mn > 100) fail();
            if (P >= L) fail();
            if (S[P] == '}') {
                P++;
                mx = mn;
            } else if (S[P] == ',') {
                P++;
                if (P < L && S[P] == '}') {
                    P++;
                    mx = -1;
                } else {
                    mx = parse_num();
                    if (mx > 100) fail();
                    if (P >= L || S[P] != '}') fail();
                    P++;
                }
            } else {
                fail();
            }
            if (mx != -1 && mn > mx) fail();
        } else {
            break;
        }
        a = mkrep(a, mn, mx);
    }
    return a;
}

static int parse_branch(void) {
    int head = -1, tail = -1, cnt = 0;
    while (P < L && S[P] != '|' && S[P] != ')') {
        int p = parse_piece();
        if (head < 0) head = p;
        else pn[tail].next = p;
        tail = p;
        cnt++;
    }
    if (cnt == 0) return newp(P_EMPTY);
    if (cnt == 1) return head;
    int c = newp(P_CAT);
    pn[c].first = head;
    return c;
}

static int parse_regex(void) {
    int b = parse_branch();
    if (P >= L || S[P] != '|') return b;
    int a = newp(P_ALT);
    pn[a].first = b;
    int tail = b;
    while (P < L && S[P] == '|') {
        P++;
        int c = parse_branch();
        pn[tail].next = c;
        tail = c;
    }
    return a;
}

static int calc_emp(int n) {
    int e;
    switch (pn[n].type) {
    case P_SET:
        e = 0;
        break;
    case P_EMPTY:
        e = 1;
        break;
    case P_CAT:
    case P_ALT:
        e = 1;
        for (int c = pn[n].first; c >= 0; c = pn[c].next)
            if (!calc_emp(c)) e = 0;
        break;
    default: {
        int ce = calc_emp(pn[n].first);
        e = (pn[n].mx == 0) || ce;
        break;
    }
    }
    pn[n].emp = e;
    return e;
}

/* NFA */
typedef struct {
    int type; /* 0 CHAR, 1 SPLIT, 2 MATCH */
    int o1, o2;
    uint64_t b[4];
} NState;

static NState *ns = NULL;
static int nns = 0, cns = 0;

static int news(int type, int o1, int o2) {
    if (nns == cns) {
        cns = cns ? cns * 2 : 256;
        ns = realloc(ns, sizeof(NState) * (size_t)cns);
        if (!ns) exit(1);
    }
    NState *s = &ns[nns];
    memset(s, 0, sizeof *s);
    s->type = type;
    s->o1 = o1;
    s->o2 = o2;
    return nns++;
}

static int compile(int n, int next);

static int compile_seq(int c, int next) {
    if (c < 0) return next;
    int rest = compile_seq(pn[c].next, next);
    return compile(c, rest);
}

static int compile(int n, int next) {
    if (pn[n].emp) return next;
    switch (pn[n].type) {
    case P_SET: {
        int s = news(0, next, -1);
        for (int i = 0; i < 4; i++) ns[s].b[i] = pn[n].b[i];
        return s;
    }
    case P_CAT:
        return compile_seq(pn[n].first, next);
    case P_ALT: {
        int start = -1, seen = 0;
        for (int c = pn[n].first; c >= 0; c = pn[c].next) {
            if (pn[c].emp) {
                if (seen) continue;
                seen = 1;
            }
            int b = compile(c, next);
            if (start < 0) start = b;
            else start = news(1, b, start);
        }
        return start;
    }
    case P_REP: {
        int child = pn[n].first, mn = pn[n].mn, mx = pn[n].mx;
        int tail;
        if (mx == -1) {
            int ls = news(1, -1, next);
            int body = compile(child, ls);
            ns[ls].o1 = body;
            tail = ls;
        } else {
            tail = next;
            for (int i = 0; i < mx - mn; i++) {
                int b = compile(child, tail);
                tail = news(1, b, next);
            }
        }
        for (int i = 0; i < mn; i++) tail = compile(child, tail);
        return tail;
    }
    default:
        break;
    }
    return next;
}

/* simulation */
static int *curl = NULL, *nxtl = NULL, *mark = NULL, *stk = NULL;
static int ccnt, ncnt, gen = 0, startst, matchst;

static void addst(int s) {
    int sp = 0;
    stk[sp++] = s;
    while (sp) {
        int t = stk[--sp];
        if (mark[t] == gen) continue;
        mark[t] = gen;
        if (ns[t].type == 1) {
            stk[sp++] = ns[t].o2;
            stk[sp++] = ns[t].o1;
        } else {
            nxtl[ncnt++] = t;
        }
    }
}

static int run(const char *s, size_t len) {
    gen++;
    ncnt = 0;
    addst(startst);
    int *t = curl; curl = nxtl; nxtl = t;
    ccnt = ncnt;
    for (size_t i = 0; i < len && ccnt > 0; i++) {
        unsigned c = (unsigned char)s[i];
        gen++;
        ncnt = 0;
        for (int j = 0; j < ccnt; j++) {
            int st = curl[j];
            if (ns[st].type == 0 && ((ns[st].b[c >> 6] >> (c & 63)) & 1ULL))
                addst(ns[st].o1);
        }
        t = curl; curl = nxtl; nxtl = t;
        ccnt = ncnt;
    }
    if (ccnt == 0) return 0;
    for (int j = 0; j < ccnt; j++)
        if (ns[curl[j]].type == 2) return 1;
    return 0;
}

/* input */
static char *buf = NULL;
static size_t bl = 0, bp = 0;

static const char *nextline(size_t *len) {
    if (bp >= bl) { *len = 0; return ""; }
    size_t st = bp;
    while (bp < bl && buf[bp] != '\n') bp++;
    size_t e = bp;
    if (bp < bl) bp++;
    if (e > st && buf[e - 1] == '\r') e--;
    *len = e - st;
    return buf + st;
}

int main(void) {
    size_t cap = 1 << 20;
    buf = malloc(cap + 1);
    if (!buf) return 1;
    bl = 0;
    for (;;) {
        if (bl == cap) {
            cap *= 2;
            buf = realloc(buf, cap + 1);
            if (!buf) return 1;
        }
        size_t n = fread(buf + bl, 1, cap - bl, stdin);
        if (n == 0) break;
        bl += n;
    }
    buf[bl] = 0;
    bp = 0;

    while (bp < bl) {
        size_t pl;
        const char *pat = nextline(&pl);
        size_t kl;
        const char *kp = nextline(&kl);
        long k = 0;
        for (size_t i = 0; i < kl; i++)
            if (kp[i] >= '0' && kp[i] <= '9') k = k * 10 + (kp[i] - '0');

        npn = 0;
        S = pat;
        L = (int)pl;
        P = 0;
        int valid = 0;
        if (setjmp(jb) == 0) {
            root = parse_regex();
            if (P != L) fail();
            valid = 1;
        }
        if (!valid) {
            puts("INVALID");
            for (long i = 0; i < k; i++) {
                size_t sl;
                nextline(&sl);
            }
            continue;
        }
        if (k == 0) continue;

        calc_emp(root);
        nns = 0;
        matchst = news(2, -1, -1);
        startst = compile(root, matchst);
        curl = malloc(sizeof(int) * (size_t)(nns + 1));
        nxtl = malloc(sizeof(int) * (size_t)(nns + 1));
        mark = calloc((size_t)(nns + 1), sizeof(int));
        stk = malloc(sizeof(int) * (size_t)(2 * nns + 4));

        for (long i = 0; i < k; i++) {
            size_t sl;
            const char *sp = nextline(&sl);
            puts(run(sp, sl) ? "YES" : "NO");
        }

        free(curl);
        free(nxtl);
        free(mark);
        free(stk);
        curl = nxtl = NULL;
        mark = NULL;
        stk = NULL;
    }
    free(buf);
    free(pn);
    free(ns);
    return 0;
}
```