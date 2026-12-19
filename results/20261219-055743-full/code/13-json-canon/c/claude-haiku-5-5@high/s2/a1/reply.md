```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>

static unsigned char *in;
static size_t n, p;
static size_t errpos;
static jmp_buf jb;
static long long surr_pos = -1;

typedef struct Node Node;
typedef struct { unsigned char *k; size_t kl; size_t kpos; Node *v; } Member;
struct Node {
    int type; /* 0 obj,1 arr,2 str,3 num,4 true,5 false,6 null */
    unsigned char *s;
    size_t len;
    Member *m; size_t nm, capm;
    Node **e; size_t ne, cape;
};

static void fail(size_t at) { errpos = at; longjmp(jb, 1); }

static void *xmalloc(size_t sz) {
    void *q = malloc(sz ? sz : 1);
    if (!q) exit(1);
    return q;
}

static Node *newnode(int t) {
    Node *x = xmalloc(sizeof *x);
    memset(x, 0, sizeof *x);
    x->type = t;
    return x;
}

static void push_m(Node *o, Member mm) {
    if (o->nm == o->capm) {
        o->capm = o->capm ? o->capm * 2 : 4;
        o->m = realloc(o->m, o->capm * sizeof(Member));
        if (!o->m) exit(1);
    }
    o->m[o->nm++] = mm;
}

static void push_e(Node *a, Node *v) {
    if (a->ne == a->cape) {
        a->cape = a->cape ? a->cape * 2 : 4;
        a->e = realloc(a->e, a->cape * sizeof(Node *));
        if (!a->e) exit(1);
    }
    a->e[a->ne++] = v;
}

#define ISDIG(c) ((c) >= '0' && (c) <= '9')

static void ws(void) {
    while (p < n && (in[p] == ' ' || in[p] == '\t' || in[p] == '\n')) p++;
}

static int hexval(unsigned char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static unsigned long read4(size_t pos) {
    unsigned long v = 0;
    for (int i = 0; i < 4; i++) v = v * 16 + (unsigned long)hexval(in[pos + i]);
    return v;
}

static void encode(unsigned char *buf, size_t *o, unsigned long cp) {
    if (cp < 0x80) {
        buf[(*o)++] = (unsigned char)cp;
    } else if (cp < 0x800) {
        buf[(*o)++] = (unsigned char)(0xC0 | (cp >> 6));
        buf[(*o)++] = (unsigned char)(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        buf[(*o)++] = (unsigned char)(0xE0 | (cp >> 12));
        buf[(*o)++] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        buf[(*o)++] = (unsigned char)(0x80 | (cp & 0x3F));
    } else {
        buf[(*o)++] = (unsigned char)(0xF0 | (cp >> 18));
        buf[(*o)++] = (unsigned char)(0x80 | ((cp >> 12) & 0x3F));
        buf[(*o)++] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        buf[(*o)++] = (unsigned char)(0x80 | (cp & 0x3F));
    }
}

static void unpaired(size_t bs) {
    if (surr_pos < 0) surr_pos = (long long)bs;
}

/* p is at opening quote on entry */
static unsigned char *parse_str(size_t *outlen) {
    size_t start = p;
    p++;
    for (;;) {
        if (p >= n) fail(n);
        unsigned char c = in[p];
        if (c == '"') { p++; break; }
        if (c == '\\') {
            p++;
            if (p >= n) fail(p);
            unsigned char e = in[p];
            if (e == '"' || e == '\\' || e == '/' || e == 'b' || e == 'f' ||
                e == 'n' || e == 'r' || e == 't') {
                p++;
            } else if (e == 'u') {
                p++;
                for (int i = 0; i < 4; i++) {
                    if (p >= n || hexval(in[p]) < 0) fail(p);
                    p++;
                }
            } else {
                fail(p);
            }
        } else if (c < 0x20) {
            fail(p);
        } else {
            p++;
        }
    }
    size_t end = p; /* index after closing quote */
    unsigned char *buf = xmalloc(end - start + 1);
    size_t o = 0;
    size_t i = start + 1;
    while (i < end - 1) {
        unsigned char c = in[i];
        if (c != '\\') { buf[o++] = c; i++; continue; }
        size_t bs = i;
        unsigned char e = in[i + 1];
        if (e != 'u') {
            unsigned char v = 0;
            switch (e) {
                case '"': v = '"'; break;
                case '\\': v = '\\'; break;
                case '/': v = '/'; break;
                case 'b': v = 8; break;
                case 'f': v = 12; break;
                case 'n': v = 10; break;
                case 'r': v = 13; break;
                case 't': v = 9; break;
                default: v = e; break;
            }
            buf[o++] = v;
            i += 2;
            continue;
        }
        unsigned long cp = read4(i + 2);
        i += 6;
        if (cp >= 0xD800 && cp <= 0xDBFF) {
            int paired = 0;
            if (i + 1 < end - 1 && in[i] == '\\' && in[i + 1] == 'u') {
                unsigned long lo = read4(i + 2);
                if (lo >= 0xDC00 && lo <= 0xDFFF) {
                    cp = 0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00);
                    i += 6;
                    paired = 1;
                }
            }
            if (!paired) unpaired(bs);
        } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
            unpaired(bs);
        }
        encode(buf, &o, cp);
    }
    *outlen = o;
    return buf;
}

static void lit(const char *w) {
    for (size_t i = 0; w[i]; i++) {
        if (p >= n || in[p] != (unsigned char)w[i]) fail(p);
        p++;
    }
}

static Node *parse_value(void);

static Node *parse_num(void) {
    size_t st = p;
    if (in[p] == '-') p++;
    if (p >= n) fail(p);
    if (in[p] == '0') {
        p++;
    } else if (in[p] >= '1' && in[p] <= '9') {
        p++;
        while (p < n && ISDIG(in[p])) p++;
    } else {
        fail(p);
    }
    if (p < n && in[p] == '.') {
        p++;
        if (p >= n || !ISDIG(in[p])) fail(p);
        while (p < n && ISDIG(in[p])) p++;
    }
    if (p < n && (in[p] == 'e' || in[p] == 'E')) {
        p++;
        if (p < n && (in[p] == '+' || in[p] == '-')) p++;
        if (p >= n || !ISDIG(in[p])) fail(p);
        while (p < n && ISDIG(in[p])) p++;
    }
    Node *x = newnode(3);
    x->s = in + st;
    x->len = p - st;
    return x;
}

static Node *parse_obj(void) {
    p++; /* '{' */
    Node *o = newnode(0);
    ws();
    if (p < n && in[p] == '}') { p++; return o; }
    for (;;) {
        if (p >= n || in[p] != '"') fail(p);
        size_t kpos = p;
        size_t kl = 0;
        unsigned char *k = parse_str(&kl);
        ws();
        if (p >= n || in[p] != ':') fail(p);
        p++;
        ws();
        Node *v = parse_value();
        Member mm;
        mm.k = k; mm.kl = kl; mm.kpos = kpos; mm.v = v;
        push_m(o, mm);
        ws();
        if (p < n && in[p] == ',') { p++; ws(); continue; }
        if (p < n && in[p] == '}') { p++; return o; }
        fail(p);
    }
    return NULL;
}

static Node *parse_arr(void) {
    p++; /* '[' */
    Node *a = newnode(1);
    ws();
    if (p < n && in[p] == ']') { p++; return a; }
    for (;;) {
        Node *v = parse_value();
        push_e(a, v);
        ws();
        if (p < n && in[p] == ',') { p++; ws(); continue; }
        if (p < n && in[p] == ']') { p++; return a; }
        fail(p);
    }
    return NULL;
}

static Node *parse_value(void) {
    if (p >= n) fail(p);
    unsigned char c = in[p];
    if (c == '{') return parse_obj();
    if (c == '[') return parse_arr();
    if (c == '"') {
        Node *x = newnode(2);
        x->s = parse_str(&x->len);
        return x;
    }
    if (c == '-' || ISDIG(c)) return parse_num();
    if (c == 't') { lit("true"); return newnode(4); }
    if (c == 'f') { lit("false"); return newnode(5); }
    if (c == 'n') { lit("null"); return newnode(6); }
    fail(p);
    return NULL;
}

static int cmp_key(const Member *x, const Member *y) {
    size_t l = x->kl < y->kl ? x->kl : y->kl;
    int c = memcmp(x->k, y->k, l);
    if (c) return c;
    if (x->kl < y->kl) return -1;
    if (x->kl > y->kl) return 1;
    return 0;
}

static int cmp_ptr(const void *a, const void *b) {
    const Member *x = *(const Member *const *)a;
    const Member *y = *(const Member *const *)b;
    int c = cmp_key(x, y);
    if (c) return c;
    if (x->kpos < y->kpos) return -1;
    if (x->kpos > y->kpos) return 1;
    return 0;
}

static int cmp_mem(const void *a, const void *b) {
    return cmp_key((const Member *)a, (const Member *)b);
}

static Member *best = NULL;

static void dup_walk(Node *x) {
    if (x->type == 0) {
        if (x->nm >= 2) {
            Member **ptr = xmalloc(sizeof(Member *) * x->nm);
            for (size_t i = 0; i < x->nm; i++) ptr[i] = &x->m[i];
            qsort(ptr, x->nm, sizeof(Member *), cmp_ptr);
            for (size_t i = 1; i < x->nm; i++) {
                if (cmp_key(ptr[i - 1], ptr[i]) == 0) {
                    if (!best || ptr[i]->kpos < best->kpos) best = ptr[i];
                }
            }
            free(ptr);
        }
        for (size_t i = 0; i < x->nm; i++) dup_walk(x->m[i].v);
    } else if (x->type == 1) {
        for (size_t i = 0; i < x->ne; i++) dup_walk(x->e[i]);
    }
}

static void write_str(const unsigned char *s, size_t len) {
    putchar('"');
    for (size_t i = 0; i < len; i++) {
        unsigned char c = s[i];
        switch (c) {
            case '"': fputs("\\\"", stdout); break;
            case '\\': fputs("\\\\", stdout); break;
            case 8: fputs("\\b", stdout); break;
            case 12: fputs("\\f", stdout); break;
            case 10: fputs("\\n", stdout); break;
            case 13: fputs("\\r", stdout); break;
            case 9: fputs("\\t", stdout); break;
            default:
                if (c < 0x20) printf("\\u00%02x", (unsigned)c);
                else putchar(c);
                break;
        }
    }
    putchar('"');
}

static void emit(Node *x) {
    switch (x->type) {
        case 0:
            qsort(x->m, x->nm, sizeof(Member), cmp_mem);
            putchar('{');
            for (size_t i = 0; i < x->nm; i++) {
                if (i) putchar(',');
                write_str(x->m[i].k, x->m[i].kl);
                putchar(':');
                emit(x->m[i].v);
            }
            putchar('}');
            break;
        case 1:
            putchar('[');
            for (size_t i = 0; i < x->ne; i++) {
                if (i) putchar(',');
                emit(x->e[i]);
            }
            putchar(']');
            break;
        case 2:
            write_str(x->s, x->len);
            break;
        case 3:
            fwrite(x->s, 1, x->len, stdout);
            break;
        case 4:
            fputs("true", stdout);
            break;
        case 5:
            fputs("false", stdout);
            break;
        case 6:
            fputs("null", stdout);
            break;
    }
}

int main(void) {
    size_t cap = 1 << 16;
    in = xmalloc(cap);
    n = 0;
    for (;;) {
        if (n == cap) {
            cap *= 2;
            in = realloc(in, cap);
            if (!in) exit(1);
        }
        size_t r = fread(in + n, 1, cap - n, stdin);
        if (r == 0) break;
        n += r;
    }

    if (setjmp(jb)) {
        printf("ERROR %zu\n", errpos);
        return 0;
    }

    p = 0;
    ws();
    Node *root = parse_value();
    ws();
    if (p != n) fail(p);

    if (surr_pos >= 0) {
        printf("SURROGATE %lld\n", surr_pos);
        return 0;
    }

    dup_walk(root);
    if (best) {
        fputs("DUPLICATE ", stdout);
        write_str(best->k, best->kl);
        putchar('\n');
        return 0;
    }

    emit(root);
    putchar('\n');
    return 0;
}
```