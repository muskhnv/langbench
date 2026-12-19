## Approach

The program runs in four phases, matching the required check order:

1. **Syntax.** A recursive-descent parser builds a tree and checks the grammar. Every byte is checked against the current grammar state, so the first byte that cannot continue a valid text is the error offset. A missing byte at end of input reports the input length. The first syntax error prints `ERROR <offset>` and exits immediately.
2. **Surrogates.** While decoding strings, each `\u` escape is classified. A high surrogate followed directly by a low-surrogate escape forms a pair. Any other escape in D800..DFFF is unpaired. The backslash offset of the first unpaired escape is recorded, since strings are visited in document order. This is reported only after the whole input parses.
3. **Duplicate keys.** For each object, members are sorted by (decoded key, index). Within a run of equal keys, the member at the second-smallest index is the repeat. The minimum over each object's repeats is then compared globally by key offset, so the earliest second occurrence wins.
4. **Canonical output.** Objects are sorted by decoded key bytes (memcmp order, with the shorter prefix first, which equals code point order for UTF-8). Strings are re-escaped with the required rules, and numbers are copied verbatim.

Decoded strings are stored as UTF-8 bytes, so key equality and ordering reduce to byte comparisons.

I have not compiled or run this code.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static unsigned char *S;
static size_t N;
static size_t pos;
static unsigned char *scratch;

static int surr_found = 0;
static size_t surr_off = 0;

static int dup_found = 0;
static size_t dup_off = 0;
static void *dup_key = NULL;

typedef struct { unsigned char *p; size_t len; } Buf;
typedef struct Node Node;
typedef struct { Buf key; size_t koff; Node *val; } Member;

enum { T_OBJ, T_ARR, T_STR, T_NUM, T_TRUE, T_FALSE, T_NULL };

struct Node {
    int type;
    Buf str;
    Member *mem; size_t nm, capm;
    Node **items; size_t ni, capi;
};

static void fail(size_t off) {
    printf("ERROR %zu\n", off);
    exit(0);
}

static int at(size_t i) { return i < N ? (int)S[i] : -1; }

static int hexval(int c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static void ws(void) {
    while (1) {
        int c = at(pos);
        if (c == ' ' || c == '\t' || c == '\n') pos++;
        else break;
    }
}

static Node *new_node(int type) {
    Node *nd = calloc(1, sizeof(Node));
    if (!nd) { fprintf(stderr, "oom\n"); exit(1); }
    nd->type = type;
    return nd;
}

static size_t put_utf8(unsigned char *d, unsigned cp) {
    if (cp < 0x80) { d[0] = (unsigned char)cp; return 1; }
    if (cp < 0x800) {
        d[0] = (unsigned char)(0xC0 | (cp >> 6));
        d[1] = (unsigned char)(0x80 | (cp & 0x3F));
        return 2;
    }
    if (cp < 0x10000) {
        d[0] = (unsigned char)(0xE0 | (cp >> 12));
        d[1] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        d[2] = (unsigned char)(0x80 | (cp & 0x3F));
        return 3;
    }
    d[0] = (unsigned char)(0xF0 | (cp >> 18));
    d[1] = (unsigned char)(0x80 | ((cp >> 12) & 0x3F));
    d[2] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
    d[3] = (unsigned char)(0x80 | (cp & 0x3F));
    return 4;
}

/* peek a \uXXXX escape at i without failing */
static int peek_u(size_t i, unsigned *v) {
    if (i + 6 > N) return 0;
    if (S[i] != '\\' || S[i + 1] != 'u') return 0;
    unsigned x = 0;
    for (int k = 0; k < 4; k++) {
        int h = hexval(S[i + 2 + k]);
        if (h < 0) return 0;
        x = x * 16 + (unsigned)h;
    }
    *v = x;
    return 1;
}

static void record_unpaired(size_t off) {
    if (!surr_found) { surr_found = 1; surr_off = off; }
}

static void parse_string(Buf *out) {
    size_t w = 0;
    pos++; /* opening quote */
    for (;;) {
        int c = at(pos);
        if (c < 0) fail(pos);
        if (c == '"') { pos++; break; }
        if (c < 0x20) fail(pos);
        if (c != '\\') {
            scratch[w++] = (unsigned char)c;
            pos++;
            continue;
        }
        size_t bs = pos;
        int e = at(pos + 1);
        if (e < 0) fail(pos + 1);
        switch (e) {
            case '"': scratch[w++] = '"'; pos += 2; break;
            case '\\': scratch[w++] = '\\'; pos += 2; break;
            case '/': scratch[w++] = '/'; pos += 2; break;
            case 'b': scratch[w++] = 0x08; pos += 2; break;
            case 'f': scratch[w++] = 0x0C; pos += 2; break;
            case 'n': scratch[w++] = 0x0A; pos += 2; break;
            case 'r': scratch[w++] = 0x0D; pos += 2; break;
            case 't': scratch[w++] = 0x09; pos += 2; break;
            case 'u': {
                unsigned v = 0;
                for (int k = 0; k < 4; k++) {
                    size_t idx = pos + 2 + k;
                    int h = at(idx);
                    if (h < 0) fail(idx);
                    int hv = hexval(h);
                    if (hv < 0) fail(idx);
                    v = v * 16 + (unsigned)hv;
                }
                pos += 6;
                if (v >= 0xD800 && v <= 0xDBFF) {
                    unsigned lo = 0;
                    if (peek_u(pos, &lo) && lo >= 0xDC00 && lo <= 0xDFFF) {
                        unsigned cp = 0x10000 + (v - 0xD800) * 0x400 + (lo - 0xDC00);
                        pos += 6;
                        w += put_utf8(scratch + w, cp);
                    } else {
                        record_unpaired(bs);
                        w += put_utf8(scratch + w, v);
                    }
                } else if (v >= 0xDC00 && v <= 0xDFFF) {
                    record_unpaired(bs);
                    w += put_utf8(scratch + w, v);
                } else {
                    w += put_utf8(scratch + w, v);
                }
                break;
            }
            default:
                fail(pos + 1);
        }
    }
    out->p = malloc(w ? w : 1);
    if (!out->p) { fprintf(stderr, "oom\n"); exit(1); }
    memcpy(out->p, scratch, w);
    out->len = w;
}

static Node *parse_value(void);

static void push_mem(Node *nd, Member m) {
    if (nd->nm == nd->capm) {
        nd->capm = nd->capm ? nd->capm * 2 : 4;
        nd->mem = realloc(nd->mem, nd->capm * sizeof(Member));
        if (!nd->mem) { fprintf(stderr, "oom\n"); exit(1); }
    }
    nd->mem[nd->nm++] = m;
}

static void push_item(Node *nd, Node *v) {
    if (nd->ni == nd->capi) {
        nd->capi = nd->capi ? nd->capi * 2 : 4;
        nd->items = realloc(nd->items, nd->capi * sizeof(Node *));
        if (!nd->items) { fprintf(stderr, "oom\n"); exit(1); }
    }
    nd->items[nd->ni++] = v;
}

static Node *parse_object(void) {
    Node *nd = new_node(T_OBJ);
    pos++; /* '{' */
    ws();
    if (at(pos) == '}') { pos++; return nd; }
    for (;;) {
        if (at(pos) != '"') fail(pos);
        Member m;
        m.koff = pos;
        parse_string(&m.key);
        ws();
        if (at(pos) != ':') fail(pos);
        pos++;
        ws();
        m.val = parse_value();
        push_mem(nd, m);
        ws();
        int c = at(pos);
        if (c == ',') {
            pos++;
            ws();
            continue;
        }
        if (c == '}') { pos++; return nd; }
        fail(pos);
    }
}

static Node *parse_array(void) {
    Node *nd = new_node(T_ARR);
    pos++; /* '[' */
    ws();
    if (at(pos) == ']') { pos++; return nd; }
    for (;;) {
        Node *v = parse_value();
        push_item(nd, v);
        ws();
        int c = at(pos);
        if (c == ',') {
            pos++;
            ws();
            continue;
        }
        if (c == ']') { pos++; return nd; }
        fail(pos);
    }
}

static void lit(const char *w, int type, Node **out) {
    size_t L = strlen(w);
    for (size_t i = 0; i < L; i++) {
        if (at(pos) != (unsigned char)w[i]) fail(pos);
        pos++;
    }
    *out = new_node(type);
}

static int isdig(int c) { return c >= '0' && c <= '9'; }

static Node *parse_number(void) {
    size_t start = pos;
    if (at(pos) == '-') pos++;
    int c = at(pos);
    if (c == '0') {
        pos++;
    } else if (c >= '1' && c <= '9') {
        while (isdig(at(pos))) pos++;
    } else {
        fail(pos);
    }
    if (at(pos) == '.') {
        pos++;
        if (!isdig(at(pos))) fail(pos);
        while (isdig(at(pos))) pos++;
    }
    if (at(pos) == 'e' || at(pos) == 'E') {
        pos++;
        if (at(pos) == '+' || at(pos) == '-') pos++;
        if (!isdig(at(pos))) fail(pos);
        while (isdig(at(pos))) pos++;
    }
    Node *nd = new_node(T_NUM);
    size_t L = pos - start;
    nd->str.p = malloc(L ? L : 1);
    if (!nd->str.p) { fprintf(stderr, "oom\n"); exit(1); }
    memcpy(nd->str.p, S + start, L);
    nd->str.len = L;
    return nd;
}

static Node *parse_value(void) {
    int c = at(pos);
    if (c == '{') return parse_object();
    if (c == '[') return parse_array();
    if (c == '"') {
        Node *nd = new_node(T_STR);
        parse_string(&nd->str);
        return nd;
    }
    if (c == '-' || isdig(c)) return parse_number();
    Node *nd = NULL;
    if (c == 't') { lit("true", T_TRUE, &nd); return nd; }
    if (c == 'f') { lit("false", T_FALSE, &nd); return nd; }
    if (c == 'n') { lit("null", T_NULL, &nd); return nd; }
    fail(pos);
    return NULL;
}

static int keycmp(const Buf *a, const Buf *b) {
    size_t m = a->len < b->len ? a->len : b->len;
    int r = m ? memcmp(a->p, b->p, m) : 0;
    if (r) return r;
    return (a->len > b->len) - (a->len < b->len);
}

static Member *cur_mem;

static int cmp_idx(const void *a, const void *b) {
    size_t x = *(const size_t *)a, y = *(const size_t *)b;
    int r = keycmp(&cur_mem[x].key, &cur_mem[y].key);
    if (r) return r;
    return (x > y) - (x < y);
}

static int cmp_mem(const void *a, const void *b) {
    const Member *x = a, *y = b;
    return keycmp(&x->key, &y->key);
}

static void check_dup(Node *nd) {
    if (nd->type == T_OBJ) {
        size_t n = nd->nm;
        if (n >= 2) {
            size_t *idx = malloc(n * sizeof(size_t));
            if (!idx) { fprintf(stderr, "oom\n"); exit(1); }
            for (size_t i = 0; i < n; i++) idx[i] = i;
            cur_mem = nd->mem;
            qsort(idx, n, sizeof(size_t), cmp_idx);
            size_t best = SIZE_MAX;
            for (size_t g = 0; g + 1 < n; g++) {
                if (keycmp(&nd->mem[idx[g]].key, &nd->mem[idx[g + 1]].key) == 0) {
                    if (idx[g + 1] < best) best = idx[g + 1];
                }
            }
            if (best != SIZE_MAX) {
                Member *m = &nd->mem[best];
                if (!dup_found || m->koff < dup_off) {
                    dup_found = 1;
                    dup_off = m->koff;
                    dup_key = &m->key;
                }
            }
            free(idx);
        }
        for (size_t i = 0; i < nd->nm; i++) check_dup(nd->mem[i].val);
    } else if (nd->type == T_ARR) {
        for (size_t i = 0; i < nd->ni; i++) check_dup(nd->items[i]);
    }
}

static void write_str(const Buf *b) {
    putchar('"');
    for (size_t i = 0; i < b->len; i++) {
        unsigned char c = b->p[i];
        switch (c) {
            case '"': fputs("\\\"", stdout); break;
            case '\\': fputs("\\\\", stdout); break;
            case 0x08: fputs("\\b", stdout); break;
            case 0x0C: fputs("\\f", stdout); break;
            case 0x0A: fputs("\\n", stdout); break;
            case 0x0D: fputs("\\r", stdout); break;
            case 0x09: fputs("\\t", stdout); break;
            default:
                if (c < 0x20) printf("\\u%04x", (unsigned)c);
                else putchar(c);
        }
    }
    putchar('"');
}

static void write_val(Node *nd) {
    switch (nd->type) {
        case T_OBJ:
            if (nd->nm > 1) qsort(nd->mem, nd->nm, sizeof(Member), cmp_mem);
            putchar('{');
            for (size_t i = 0; i < nd->nm; i++) {
                if (i) putchar(',');
                write_str(&nd->mem[i].key);
                putchar(':');
                write_val(nd->mem[i].val);
            }
            putchar('}');
            break;
        case T_ARR:
            putchar('[');
            for (size_t i = 0; i < nd->ni; i++) {
                if (i) putchar(',');
                write_val(nd->items[i]);
            }
            putchar(']');
            break;
        case T_STR:
            write_str(&nd->str);
            break;
        case T_NUM:
            fwrite(nd->str.p, 1, nd->str.len, stdout);
            break;
        case T_TRUE: fputs("true", stdout); break;
        case T_FALSE: fputs("false", stdout); break;
        case T_NULL: fputs("null", stdout); break;
    }
}

int main(void) {
    size_t cap = 1 << 16;
    S = malloc(cap);
    if (!S) { fprintf(stderr, "oom\n"); return 1; }
    N = 0;
    for (;;) {
        if (N == cap) {
            cap *= 2;
            S = realloc(S, cap);
            if (!S) { fprintf(stderr, "oom\n"); return 1; }
        }
        size_t r = fread(S + N, 1, cap - N, stdin);
        if (r == 0) break;
        N += r;
    }
    scratch = malloc(N + 8);
    if (!scratch) { fprintf(stderr, "oom\n"); return 1; }

    pos = 0;
    ws();
    Node *root = parse_value();
    ws();
    if (pos < N) fail(pos);

    if (surr_found) {
        printf("SURROGATE %zu\n", surr_off);
        return 0;
    }

    check_dup(root);
    if (dup_found) {
        fputs("DUPLICATE ", stdout);
        write_str((const Buf *)dup_key);
        putchar('\n');
        return 0;
    }

    write_val(root);
    putchar('\n');
    return 0;
}
```