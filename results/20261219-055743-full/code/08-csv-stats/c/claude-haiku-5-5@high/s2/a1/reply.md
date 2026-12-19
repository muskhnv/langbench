```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char *name;
    size_t nlen;
    long long cnt;
    int allint;
    long long mn, mx, sum;
    size_t maxlen;
} Col;

static Col *cols = NULL;
static int ncols = 0, capcols = 0;
static char *fb = NULL;
static size_t fbl = 0, fbc = 0;

static void fb_app(char c) {
    if (fbl + 1 > fbc) {
        fbc = fbc ? fbc * 2 : 64;
        fb = realloc(fb, fbc);
    }
    fb[fbl++] = c;
}

static void upd(Col *c, const char *s, size_t len) {
    if (len == 0) return;
    c->cnt++;
    if (len > c->maxlen) c->maxlen = len;
    if (!c->allint) return;
    size_t i = 0;
    int neg = 0;
    if (s[0] == '-') { neg = 1; i = 1; }
    if (i >= len) { c->allint = 0; return; }
    long long v = 0;
    for (; i < len; i++) {
        if (s[i] < '0' || s[i] > '9') { c->allint = 0; return; }
        v = v * 10 + (s[i] - '0');
    }
    if (neg) v = -v;
    if (c->cnt == 1) {
        c->mn = c->mx = v;
    } else {
        if (v < c->mn) c->mn = v;
        if (v > c->mx) c->mx = v;
    }
    c->sum += v;
}

int main(void) {
    size_t cap = 1 << 16, n = 0;
    char *s = malloc(cap);
    if (!s) return 1;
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

    size_t pos = 0;
    int inheader = 1;
    int col = 0;
    while (pos < n) {
        fbl = 0;
        if (s[pos] == '"') {
            pos++;
            for (;;) {
                if (pos >= n) break;
                if (s[pos] == '"') {
                    if (pos + 1 < n && s[pos + 1] == '"') {
                        fb_app('"');
                        pos += 2;
                    } else {
                        pos++;
                        break;
                    }
                } else {
                    fb_app(s[pos]);
                    pos++;
                }
            }
            while (pos < n && s[pos] != ',' && s[pos] != '\n') {
                fb_app(s[pos]);
                pos++;
            }
        } else {
            while (pos < n && s[pos] != ',' && s[pos] != '\n') {
                fb_app(s[pos]);
                pos++;
            }
        }

        if (inheader) {
            if (ncols == capcols) {
                capcols = capcols ? capcols * 2 : 16;
                cols = realloc(cols, sizeof(Col) * capcols);
            }
            Col *c = &cols[ncols++];
            c->name = malloc(fbl + 1);
            memcpy(c->name, fb, fbl);
            c->nlen = fbl;
            c->cnt = 0;
            c->allint = 1;
            c->mn = c->mx = c->sum = 0;
            c->maxlen = 0;
        } else if (col < ncols) {
            upd(&cols[col], fb, fbl);
        }
        col++;

        if (pos < n && s[pos] == ',') {
            pos++;
            continue;
        }
        if (pos < n) pos++; /* skip '\n' */
        inheader = 0;
        col = 0;
    }

    for (int i = 0; i < ncols; i++) {
        Col *c = &cols[i];
        fwrite(c->name, 1, c->nlen, stdout);
        if (c->cnt == 0) {
            printf(": empty\n");
        } else if (c->allint) {
            printf(": int count=%lld min=%lld max=%lld sum=%lld\n",
                   c->cnt, c->mn, c->mx, c->sum);
        } else {
            printf(": text count=%lld maxlen=%zu\n", c->cnt, c->maxlen);
        }
    }
    return 0;
}
```