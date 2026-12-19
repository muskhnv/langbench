```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

typedef struct {
    char *name;
    size_t nonempty;
    int allint;
    long long mn, mx, sum;
    size_t maxlen;
} Col;

static char *cur = NULL;
static size_t curlen = 0, curcap = 0;

static void push(char c) {
    if (curlen + 1 >= curcap) {
        size_t nc = curcap ? curcap * 2 : 256;
        char *t = realloc(cur, nc);
        if (!t) exit(1);
        cur = t;
        curcap = nc;
    }
    cur[curlen++] = c;
}

static Col *cols = NULL;
static size_t colcap = 0;
static size_t ncols = 0;

static void ensure_col(size_t f) {
    if (f < colcap) return;
    size_t nc = colcap ? colcap : 4;
    while (nc <= f) nc *= 2;
    Col *t = realloc(cols, nc * sizeof(Col));
    if (!t) exit(1);
    for (size_t i = colcap; i < nc; i++) {
        t[i].name = NULL;
        t[i].nonempty = 0;
        t[i].allint = 1;
        t[i].mn = LLONG_MAX;
        t[i].mx = LLONG_MIN;
        t[i].sum = 0;
        t[i].maxlen = 0;
    }
    cols = t;
    colcap = nc;
}

static void handle_field(size_t rec, size_t f) {
    ensure_col(f);
    if (rec == 0) {
        char *s = malloc(curlen + 1);
        if (!s) exit(1);
        memcpy(s, cur, curlen);
        s[curlen] = '\0';
        cols[f].name = s;
        ncols = f + 1;
        return;
    }
    if (f >= ncols) return;
    Col *c = &cols[f];
    if (curlen == 0) return;
    c->nonempty++;
    if (curlen > c->maxlen) c->maxlen = curlen;
    if (c->allint) {
        size_t i = 0;
        int neg = 0;
        if (cur[0] == '-') { neg = 1; i = 1; }
        int ok = (i < curlen);
        long long val = 0;
        for (size_t j = i; ok && j < curlen; j++) {
            if (cur[j] < '0' || cur[j] > '9') { ok = 0; break; }
            val = val * 10 + (cur[j] - '0');
        }
        if (!ok) {
            c->allint = 0;
            return;
        }
        if (neg) val = -val;
        if (val < c->mn) c->mn = val;
        if (val > c->mx) c->mx = val;
        c->sum += val;
    }
}

int main(void) {
    size_t cap = 1 << 16, n = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;
    size_t r;
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            char *t = realloc(buf, cap);
            if (!t) return 1;
            buf = t;
        }
    }

    size_t pos = 0;
    size_t rec = 0;
    while (pos < n) {
        size_t f = 0;
        for (;;) {
            curlen = 0;
            if (pos < n && buf[pos] == '"') {
                pos++;
                while (pos < n) {
                    if (buf[pos] == '"') {
                        if (pos + 1 < n && buf[pos + 1] == '"') {
                            push('"');
                            pos += 2;
                        } else {
                            pos++;
                            break;
                        }
                    } else {
                        push(buf[pos]);
                        pos++;
                    }
                }
                while (pos < n && buf[pos] != ',' && buf[pos] != '\n') {
                    push(buf[pos]);
                    pos++;
                }
            } else {
                while (pos < n && buf[pos] != ',' && buf[pos] != '\n') {
                    push(buf[pos]);
                    pos++;
                }
            }
            handle_field(rec, f);
            f++;
            if (pos >= n) break;
            if (buf[pos] == ',') {
                pos++;
                continue;
            }
            /* newline */
            pos++;
            break;
        }
        rec++;
    }

    for (size_t i = 0; i < ncols; i++) {
        Col *c = &cols[i];
        const char *name = c->name ? c->name : "";
        if (c->nonempty == 0) {
            printf("%s: empty\n", name);
        } else if (c->allint) {
            printf("%s: int count=%zu min=%lld max=%lld sum=%lld\n",
                   name, c->nonempty, c->mn, c->mx, c->sum);
        } else {
            printf("%s: text count=%zu maxlen=%zu\n",
                   name, c->nonempty, c->maxlen);
        }
    }
    return 0;
}
```