```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { unsigned char *p; size_t n, c; } Buf;

static void bput(Buf *b, const void *src, size_t k) {
    if (k == 0) return;
    if (b->n + k > b->c) {
        size_t nc = b->c ? b->c : 256;
        while (nc < b->n + k) nc *= 2;
        b->p = realloc(b->p, nc);
        if (!b->p) exit(1);
        b->c = nc;
    }
    memcpy(b->p + b->n, src, k);
    b->n += k;
}
static void bchar(Buf *b, unsigned char c) { bput(b, &c, 1); }

enum { T_OBJ, T_ARR, T_STR, T_NUM, T_TRUE, T_FALSE, T_NULL };

typedef struct Node Node;
typedef struct { unsigned char *k; size_t kl; size_t kp; Node *v; } Member;
struct Node {
    int t;
    const unsigned char *d; size_t dl;
    Member *m; size_t nm, cm;
    Node **it; size_t ni, ci;
};

static unsigned char *s;
static size_t n, pos;
static int err = 0;
static size_t errpos = 0;
static int have_sur = 0;
static size_t sur_pos = 0;
static Buf sbuf;
static int have_dup = 0;
static size_t dup_pos = 0;
static const unsigned char *dup_k = NULL;
static size_t dup_kl = 0;

static Node *newnode(int t) {
    Node *x = calloc(1, sizeof *x);
    if (!x) exit(1);
    x->t = t;
    return x;
}

static int hexv(int c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int isdig(int c) { return c >= '0' && c <= '9'; }

static int fail(size_t at) {
    if (!err) { err = 1; errpos = at; }
    return 0;
}

static int peekc(void) { return pos < n ? s[pos] : -1; }

static void skipws(void) {
    while (pos < n && (s[pos] == ' ' || s[pos] == '\t' || s[pos] == '\n')) pos++;
}

static unsigned long hex4(size_t i) {
    unsigned long v = 0;
    for (size_t k = 0; k < 4; k++) v = v * 16 + (unsigned long)hexv(s[i + k]);
    return v;
}

static void utf8_put(Buf *b, unsigned long cp) {
    unsigned char t[4];
    if (cp < 0x80) {
        bchar(b, (unsigned char)cp);
    } else if (cp < 0x800) {
        t[0] = (unsigned char)(0xC0 | (cp >> 6));
        t[1] = (unsigned char)(0x80 | (cp & 0x3F));
        bput(b, t, 2);
    } else if (cp < 0x10000) {
        t[0] = (unsigned char)(0xE0 | (cp >> 12));
        t[1] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        t[2] = (unsigned char)(0x80 | (cp & 0x3F));
        bput(b, t, 3);
    } else {
        t[0] = (unsigned char)(0xF0 | (cp >> 18));
        t[1] = (unsigned char)(0x80 | ((cp >> 12) & 0x3F));
        t[2] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
        t[3] = (unsigned char)(0x80 | (cp & 0x3F));
        bput(b, t, 4);
    }
}

static int parse_string(void) {
    pos++; /* opening quote */
    sbuf.n = 0;
    for (;;) {
        if (pos >= n) return fail(n);
        unsigned char c = s[pos];
        if (c == '"') { pos++; return 1; }
        if (c == '\\') {
            size_t bs = pos;
            pos++;
            if (pos >= n) return fail(n);
            c = s[pos];
            if (c == 'u') {
                for (size_t k = 1; k <= 4; k++) {
                    if (pos + k >= n) return fail(n);
                    if (hexv(s[pos + k]) < 0) return fail(pos + k);
                }
                unsigned long cp = hex4(pos + 1);
                pos += 5;
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    int paired = 0;
                    if (pos + 5 < n && s[pos] == '\\' && s[pos + 1] == 'u' &&
                        hexv(s[pos + 2]) >= 0 && hexv(s[pos + 3]) >= 0 &&
                        hexv(s[pos + 4]) >= 0 && hexv(s[pos + 5]) >= 0) {
                        unsigned long lo = hex4(pos + 2);
                        if (lo >= 0xDC00 && lo <= 0xDFFF) {
                            cp = 0x10000UL + ((cp - 0xD800UL) << 10) + (lo - 0xDC00UL);
                            pos += 6;
                            paired = 1;
                        }
                    }
                    if (!paired && !have_sur) { have_sur = 1; sur_pos = bs; }
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                    if (!have_sur) { have_sur = 1; sur_pos = bs; }
                }
                utf8_put(&sbuf, cp);
                continue;
            }
            int m;
            switch (c) {
                case '"': m = '"'; break;
                case '\\': m = '\\'; break;
                case '/': m = '/'; break;
                case 'b': m = 8; break;
                case 'f': m = 12; break;
                case 'n': m = 10; break;
                case 'r': m = 13; break;
                case 't': m = 9; break;
                default: return fail(pos);
            }
            bchar(&sbuf, (unsigned char)m);
            pos++;
            continue;
        }
        if (c < 0x20) return fail(pos);
        bchar(&sbuf, c);
        pos++;
    }
}

static unsigned char *dup_sbuf(void) {
    unsigned char *d = malloc(sbuf.n + 1);
    if (!d) exit(1);
    if (sbuf.n) memcpy(d, sbuf.p, sbuf.n);
    return d;
}

static Node *parse_lit(const char *w, int t) {
    size_t L = strlen(w);
    for (size_t i = 0; i < L; i++) {
        if (pos + i >= n) { fail(n); return NULL; }
        if (s[pos + i] != (unsigned char)w[i]) { fail(pos + i); return NULL; }
    }
    pos += L;
    return newnode(t);
}

static Node *parse_number(void) {
    size_t st = pos;
    if (peekc() == '-') pos++;
    if (peekc() == '0') {
        pos++;
    } else if (peekc() >= '1' && peekc() <= '9') {
        while (isdig(peekc())) pos++;
    } else {
        fail(pos);
        return NULL;
    }
    if (peekc() == '.') {
        pos++;
        if (!isdig(peekc())) { fail(pos); return NULL; }
        while (isdig(peekc())) pos++;
    }
    if (peekc() == 'e' || peekc() == 'E') {
        pos++;
        if (peekc() == '+' || peekc() == '-') pos++;
        if (!isdig(peekc())) { fail(pos); return NULL; }
        while (isdig(peekc())) pos++;
    }
    Node *x = newnode(T_NUM);
    x->d = s + st;
    x->dl = pos - st;
    return x;
}

static Node *parse_value(void);

static Node *parse_object(void) {
    Node *x = newnode(T_OBJ);
    pos++;
    skipws();
    if (peekc() == '}') { pos++; return x; }
    for (;;) {
        if (peekc() != '"') { fail(pos); return NULL; }
        size_t kp = pos;
        if (!parse_string()) return NULL;
        unsigned char *k = dup_sbuf();
        size_t kl = sbuf.n;
        skipws();
        if (peekc() != ':') { fail(pos); return NULL; }
        pos++;
        skipws();
        Node *v = parse_value();
        if (!v) return NULL;
        skipws();
        if (x->nm == x->cm) {
            x->cm = x->cm ? 2 * x->cm : 4;
            x->m = realloc(x->m, x->cm * sizeof(Member));
            if (!x->m) exit(1);
        }
        x->m[x->nm].k = k;
        x->m[x->nm].kl = kl;
        x->m[x->nm].kp = kp;
        x->m[x->nm].v = v;
        x->nm++;
        if (peekc() == ',') { pos++; skipws(); continue; }
        if (peekc() == '}') { pos++; return x; }
        fail(pos);
        return NULL;
    }
}

static Node *parse_array(void) {
    Node *x = newnode(T_ARR);
    pos++;
    skipws();
    if (peekc() == ']') { pos++; return x; }
    for (;;) {
        Node *v = parse_value();
        if (!v) return NULL;
        if (x->ni == x->ci) {
            x->ci = x->ci ? 2 * x->ci : 4;
            x->it = realloc(x->it, x->ci * sizeof(Node *));
            if (!x->it) exit(1);
        }
        x->it[x->ni++] = v;
        skipws();
        if (peekc() == ',') { pos++; skipws(); continue; }
        if (peekc() == ']') { pos++; return x; }
        fail(pos);
        return NULL;
    }
}

static Node *parse_value(void) {
    int c = peekc();
    switch (c) {
        case '{': return parse_object();
        case '[': return parse_array();
        case '"': {
            if (!parse_string()) return NULL;
            Node *x = newnode(T_STR);
            x->dl = sbuf.n;
            x->d = dup_sbuf();
            return x;
        }
        case 't': return parse_lit("true", T_TRUE);
        case 'f': return parse_lit("false", T_FALSE);
        case 'n': return parse_lit("null", T_NULL);
        default:
            if (c == '-' || isdig(c)) return parse_number();
            fail(pos);
            return NULL;
    }
}

static int cmpm(const void *a, const void *b) {
    const Member *x = a, *y = b;
    size_t m = x->kl < y->kl ? x->kl : y->kl;
    int r = memcmp(x->k, y->k, m);
    if (r) return r;
    if (x->kl != y->kl) return x->kl < y->kl ? -1 : 1;
    if (x->kp != y->kp) return x->kp < y->kp ? -1 : 1;
    return 0;
}

static void check(Node *x) {
    if (x->t == T_OBJ) {
        if (x->nm > 1) qsort(x->m, x->nm, sizeof(Member), cmpm);
        for (size_t i = 1; i < x->nm; i++) {
            Member *p = &x->m[i - 1], *q = &x->m[i];
            if (p->kl == q->kl && memcmp(p->k, q->k, p->kl) == 0) {
                if (!have_dup || q->kp < dup_pos) {
                    have_dup = 1;
                    dup_pos = q->kp;
                    dup_k = q->k;
                    dup_kl = q->kl;
                }
            }
        }
        for (size_t i = 0; i < x->nm; i++) check(x->m[i].v);
    } else if (x->t == T_ARR) {
        for (size_t i = 0; i < x->ni; i++) check(x->it[i]);
    }
}

static void emit_string(Buf *b, const unsigned char *p, size_t l) {
    static const char hx[] = "0123456789abcdef";
    bchar(b, '"');
    for (size_t i = 0; i < l; i++) {
        unsigned char c = p[i];
        switch (c) {
            case '"': bput(b, "\\\"", 2); break;
            case '\\': bput(b, "\\\\", 2); break;
            case 8: bput(b, "\\b", 2); break;
            case 12: bput(b, "\\f", 2); break;
            case 10: bput(b, "\\n", 2); break;
            case 13: bput(b, "\\r", 2); break;
            case 9: bput(b, "\\t", 2); break;
            default:
                if (c < 0x20) {
                    char e[6] = {'\\', 'u', '0', '0', hx[c >> 4], hx[c & 15]};
                    bput(b, e, 6);
                } else {
                    bchar(b, c);
                }
        }
    }
    bchar(b, '"');
}

static void emit(Node *x, Buf *b) {
    switch (x->t) {
        case T_OBJ:
            bchar(b, '{');
            for (size_t i = 0; i < x->nm; i++) {
                if (i) bchar(b, ',');
                emit_string(b, x->m[i].k, x->m[i].kl);
                bchar(b, ':');
                emit(x->m[i].v, b);
            }
            bchar(b, '}');
            break;
        case T_ARR:
            bchar(b, '[');
            for (size_t i = 0; i < x->ni; i++) {
                if (i) bchar(b, ',');
                emit(x->it[i], b);
            }
            bchar(b, ']');
            break;
        case T_STR:
            emit_string(b, x->d, x->dl);
            break;
        case T_NUM:
            bput(b, x->d, x->dl);
            break;
        case T_TRUE:
            bput(b, "true", 4);
            break;
        case T_FALSE:
            bput(b, "false", 5);
            break;
        case T_NULL:
            bput(b, "null", 4);
            break;
    }
}

int main(void) {
    size_t cap = 1 << 16;
    s = malloc(cap);
    if (!s) return 1;
    n = 0;
    for (;;) {
        if (n == cap) {
            cap *= 2;
            s = realloc(s, cap);
            if (!s) return 1;
        }
        size_t r = fread(s + n, 1, cap - n, stdin);
        if (r == 0) break;
        n += r;
    }

    pos = 0;
    skipws();
    Node *root = parse_value();
    if (root) {
        skipws();
        if (pos != n) fail(pos);
    }
    if (err) {
        printf("ERROR %zu\n", errpos);
        return 0;
    }
    if (have_sur) {
        printf("SURROGATE %zu\n", sur_pos);
        return 0;
    }
    check(root);
    if (have_dup) {
        Buf b = {0, 0, 0};
        emit_string(&b, dup_k, dup_kl);
        fputs("DUPLICATE ", stdout);
        fwrite(b.p, 1, b.n, stdout);
        putchar('\n');
        return 0;
    }
    Buf out = {0, 0, 0};
    emit(root, &out);
    fwrite(out.p, 1, out.n, stdout);
    putchar('\n');
    return 0;
}
```