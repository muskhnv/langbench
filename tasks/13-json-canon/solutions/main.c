#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/*
 * One pass of recursive descent validates the input, decodes strings and
 * builds a flat tree; a syntax error is final, so it is printed at once.
 * Every object's members are sorted by decoded key when the object closes,
 * which also brings duplicate keys next to each other.
 */

enum kind { STR, NUM, LIT, ARR, OBJ };

typedef struct {
    uint32_t key_off, key_len; /* object members: decoded key in `dec` */
    uint32_t key_pos;          /* object members: input offset of the key */
    uint32_t kind;
    uint32_t a, b; /* STR: span in `dec`; NUM/LIT: span in `in`; ARR/OBJ: span in `kids` */
} Value;

typedef struct {
    Value *v;
    size_t len, cap;
} Values;

static const unsigned char *in;
static size_t n, pos;
static unsigned char *dec; /* decoded strings; never longer than the input */
static size_t dec_len;
static Values stack, kids; /* children of open containers / of closed ones */

static size_t first_surrogate = SIZE_MAX;
static size_t dup_pos = SIZE_MAX;
static uint32_t dup_off, dup_len;

static void push(Values *vs, Value v) {
    if (vs->len == vs->cap) {
        vs->cap = vs->cap ? vs->cap * 2 : 1024;
        vs->v = realloc(vs->v, vs->cap * sizeof *vs->v);
    }
    vs->v[vs->len++] = v;
}

static _Noreturn void syntax_error(size_t off) {
    printf("ERROR %zu\n", off);
    exit(0);
}

static void expect_more(void) {
    if (pos >= n) syntax_error(n);
}

static void skip_ws(void) {
    while (pos < n && (in[pos] == ' ' || in[pos] == '\t' || in[pos] == '\n')) pos++;
}

static void put_utf8(uint32_t cp) {
    if (cp < 0x80) {
        dec[dec_len++] = (unsigned char)cp;
    } else if (cp < 0x800) {
        dec[dec_len++] = (unsigned char)(0xC0 | cp >> 6);
        dec[dec_len++] = (unsigned char)(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        dec[dec_len++] = (unsigned char)(0xE0 | cp >> 12);
        dec[dec_len++] = (unsigned char)(0x80 | (cp >> 6 & 0x3F));
        dec[dec_len++] = (unsigned char)(0x80 | (cp & 0x3F));
    } else {
        dec[dec_len++] = (unsigned char)(0xF0 | cp >> 18);
        dec[dec_len++] = (unsigned char)(0x80 | (cp >> 12 & 0x3F));
        dec[dec_len++] = (unsigned char)(0x80 | (cp >> 6 & 0x3F));
        dec[dec_len++] = (unsigned char)(0x80 | (cp & 0x3F));
    }
}

static void unpaired(size_t off) {
    if (off < first_surrogate) first_surrogate = off;
}

/* Reads up to four hex digits at in[i..]; returns how many there were. */
static int read_hex4(size_t i, uint32_t *v) {
    int k = 0;
    *v = 0;
    for (; k < 4 && i + k < n; k++) {
        unsigned char h = in[i + k];
        if (h >= '0' && h <= '9') *v = *v * 16 + (h - '0');
        else if (h >= 'a' && h <= 'f') *v = *v * 16 + (h - 'a' + 10);
        else if (h >= 'A' && h <= 'F') *v = *v * 16 + (h - 'A' + 10);
        else break;
    }
    return k;
}

/* in[pos] == '"'. Decodes the string into `dec` and returns its start there. */
static uint32_t parse_string(void) {
    uint32_t start = (uint32_t)dec_len;
    pos++;
    for (;;) {
        expect_more();
        unsigned char c = in[pos];
        if (c == '"') break;
        if (c < 0x20) syntax_error(pos);
        if (c != '\\') {
            dec[dec_len++] = c;
            pos++;
            continue;
        }
        size_t bs = pos++;
        expect_more();
        unsigned char e = in[pos++];
        if (e != 'u') {
            static const char from[] = "\"\\/bfnrt", to[] = "\"\\/\b\f\n\r\t";
            const char *p = memchr(from, e, 8);
            if (!p) syntax_error(pos - 1);
            dec[dec_len++] = (unsigned char)to[p - from];
            continue;
        }
        uint32_t v, low;
        int k = read_hex4(pos, &v);
        if (k < 4) syntax_error(pos + k);
        pos += 4;
        if (v >= 0xD800 && v <= 0xDBFF && pos + 1 < n && in[pos] == '\\' && in[pos + 1] == 'u' &&
            read_hex4(pos + 2, &low) == 4 && low >= 0xDC00 && low <= 0xDFFF) {
            put_utf8(0x10000 + ((v - 0xD800) << 10) + (low - 0xDC00));
            pos += 6;
            continue;
        }
        if (v >= 0xD800 && v <= 0xDFFF) unpaired(bs);
        put_utf8(v);
    }
    pos++;
    return start;
}

static int is_digit(size_t i) { return i < n && in[i] >= '0' && in[i] <= '9'; }

static void parse_number(void) {
    if (in[pos] == '-') pos++;
    expect_more();
    if (in[pos] == '0') pos++;
    else if (is_digit(pos)) while (is_digit(pos)) pos++;
    else syntax_error(pos);
    if (pos < n && in[pos] == '.') {
        pos++;
        expect_more();
        if (!is_digit(pos)) syntax_error(pos);
        while (is_digit(pos)) pos++;
    }
    if (pos < n && (in[pos] == 'e' || in[pos] == 'E')) {
        pos++;
        if (pos < n && (in[pos] == '+' || in[pos] == '-')) pos++;
        expect_more();
        if (!is_digit(pos)) syntax_error(pos);
        while (is_digit(pos)) pos++;
    }
}

static int key_cmp(const void *pa, const void *pb) {
    const Value *x = pa, *y = pb;
    uint32_t m = x->key_len < y->key_len ? x->key_len : y->key_len;
    int r = memcmp(dec + x->key_off, dec + y->key_off, m);
    if (r) return r;
    if (x->key_len != y->key_len) return x->key_len < y->key_len ? -1 : 1;
    return x->key_pos < y->key_pos ? -1 : x->key_pos > y->key_pos;
}

/* Moves the children pushed since `base` from the stack into `kids`. */
static void close_container(Value *v, size_t base) {
    size_t cnt = stack.len - base;
    v->a = (uint32_t)kids.len;
    v->b = (uint32_t)cnt;
    Value *ch = stack.v + base;
    if (v->kind == OBJ) {
        qsort(ch, cnt, sizeof *ch, key_cmp);
        /* equal keys are now adjacent and in input order */
        for (size_t i = 1; i < cnt; i++)
            if (ch[i].key_len == ch[i - 1].key_len &&
                memcmp(dec + ch[i].key_off, dec + ch[i - 1].key_off, ch[i].key_len) == 0 &&
                ch[i].key_pos < dup_pos) {
                dup_pos = ch[i].key_pos;
                dup_off = ch[i].key_off;
                dup_len = ch[i].key_len;
            }
    }
    for (size_t i = 0; i < cnt; i++) push(&kids, stack.v[base + i]);
    stack.len = base;
}

static Value parse_value(void) {
    expect_more();
    Value v = {0};
    unsigned char c = in[pos];
    size_t start = pos;
    if (c == '[' || c == '{') {
        int obj = c == '{';
        unsigned char close = obj ? '}' : ']';
        v.kind = obj ? OBJ : ARR;
        size_t base = stack.len;
        pos++;
        skip_ws();
        expect_more();
        if (in[pos] != close) {
            for (;;) {
                Value key = {0};
                if (obj) {
                    expect_more();
                    if (in[pos] != '"') syntax_error(pos);
                    key.key_pos = (uint32_t)pos;
                    key.key_off = parse_string();
                    key.key_len = (uint32_t)dec_len - key.key_off;
                    skip_ws();
                    expect_more();
                    if (in[pos] != ':') syntax_error(pos);
                    pos++;
                    skip_ws();
                }
                Value item = parse_value();
                item.key_off = key.key_off;
                item.key_len = key.key_len;
                item.key_pos = key.key_pos;
                push(&stack, item);
                skip_ws();
                expect_more();
                if (in[pos] == close) break;
                if (in[pos] != ',') syntax_error(pos);
                pos++;
                skip_ws();
            }
        }
        pos++;
        close_container(&v, base);
    } else if (c == '"') {
        v.kind = STR;
        v.a = parse_string();
        v.b = (uint32_t)dec_len - v.a;
    } else if (c == '-' || (c >= '0' && c <= '9')) {
        v.kind = NUM;
        parse_number();
    } else if (c == 't' || c == 'f' || c == 'n') {
        const char *lit = c == 't' ? "true" : c == 'f' ? "false" : "null";
        v.kind = LIT;
        for (; *lit; lit++, pos++) {
            expect_more();
            if (in[pos] != (unsigned char)*lit) syntax_error(pos);
        }
    } else {
        syntax_error(pos);
    }
    if (v.kind == NUM || v.kind == LIT) {
        v.a = (uint32_t)start;
        v.b = (uint32_t)(pos - start);
    }
    return v;
}

static void write_string(const unsigned char *s, size_t len) {
    static const char hex[] = "0123456789abcdef";
    putchar('"');
    for (size_t i = 0; i < len; i++) {
        unsigned char c = s[i];
        switch (c) {
        case '"': fputs("\\\"", stdout); break;
        case '\\': fputs("\\\\", stdout); break;
        case '\b': fputs("\\b", stdout); break;
        case '\f': fputs("\\f", stdout); break;
        case '\n': fputs("\\n", stdout); break;
        case '\r': fputs("\\r", stdout); break;
        case '\t': fputs("\\t", stdout); break;
        default:
            if (c < 0x20) printf("\\u00%c%c", hex[c >> 4], hex[c & 15]);
            else putchar(c);
        }
    }
    putchar('"');
}

static void emit(const Value *v) {
    switch (v->kind) {
    case STR: write_string(dec + v->a, v->b); break;
    case NUM:
    case LIT: fwrite(in + v->a, 1, v->b, stdout); break;
    default: {
        int obj = v->kind == OBJ;
        putchar(obj ? '{' : '[');
        for (uint32_t i = 0; i < v->b; i++) {
            const Value *ch = &kids.v[v->a + i];
            if (i) putchar(',');
            if (obj) {
                write_string(dec + ch->key_off, ch->key_len);
                putchar(':');
            }
            emit(ch);
        }
        putchar(obj ? '}' : ']');
    }
    }
}

static unsigned char *read_all(size_t *len) {
    size_t cap = 1 << 16, used = 0, r;
    unsigned char *buf = malloc(cap);
    while ((r = fread(buf + used, 1, cap - used, stdin)) > 0) {
        used += r;
        if (used == cap) buf = realloc(buf, cap *= 2);
    }
    *len = used;
    return buf;
}

int main(void) {
    static char outbuf[1 << 16];
    setvbuf(stdout, outbuf, _IOFBF, sizeof outbuf);

    unsigned char *buf = read_all(&n);
    in = buf;
    dec = malloc(n + 1);

    skip_ws();
    Value root = parse_value();
    skip_ws();
    if (pos < n) syntax_error(pos);

    if (first_surrogate != SIZE_MAX) {
        printf("SURROGATE %zu\n", first_surrogate);
    } else if (dup_pos != SIZE_MAX) {
        fputs("DUPLICATE ", stdout);
        write_string(dec + dup_off, dup_len);
        putchar('\n');
    } else {
        emit(&root);
        putchar('\n');
    }
    return 0;
}
