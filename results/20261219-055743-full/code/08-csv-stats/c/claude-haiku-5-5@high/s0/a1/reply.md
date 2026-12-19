```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

typedef struct {
    char *name;
    long long cnt, maxlen, min, max, sum;
    int isint;
} Col;

static Col *cols = NULL;
static size_t ncols = 0, capcols = 0;

static void ensure(size_t c) {
    if (c >= capcols) {
        size_t newcap = capcols ? capcols * 2 : 16;
        while (newcap <= c) newcap *= 2;
        cols = (Col *)realloc(cols, newcap * sizeof(Col));
        if (!cols) { fprintf(stderr, "oom\n"); exit(1); }
        for (size_t i = capcols; i < newcap; i++) {
            cols[i].name = NULL;
            cols[i].cnt = 0;
            cols[i].maxlen = 0;
            cols[i].min = LLONG_MAX;
            cols[i].max = LLONG_MIN;
            cols[i].sum = 0;
            cols[i].isint = 1;
        }
        capcols = newcap;
    }
    if (c >= ncols) ncols = c + 1;
}

static void process(size_t c, const char *s, size_t vl) {
    if (vl == 0) return;
    Col *col = &cols[c];
    col->cnt++;
    if ((long long)vl > col->maxlen) col->maxlen = (long long)vl;
    if (col->isint) {
        int ok = 1;
        size_t i = 0;
        int neg = 0;
        if (s[0] == '-') { neg = 1; i = 1; }
        if (i >= vl) ok = 0;
        long long v = 0;
        if (ok) {
            for (size_t j = i; j < vl; j++) {
                if (s[j] < '0' || s[j] > '9') { ok = 0; break; }
                v = v * 10 + (s[j] - '0');
            }
        }
        if (!ok) {
            col->isint = 0;
        } else {
            if (neg) v = -v;
            if (v < col->min) col->min = v;
            if (v > col->max) col->max = v;
            col->sum += v;
        }
    }
}

int main(void) {
    size_t cap = 1 << 16, n = 0;
    char *buf = (char *)malloc(cap);
    if (!buf) return 1;
    for (;;) {
        if (n == cap) {
            cap *= 2;
            buf = (char *)realloc(buf, cap);
            if (!buf) return 1;
        }
        size_t r = fread(buf + n, 1, cap - n, stdin);
        if (r == 0) break;
        n += r;
    }

    char *val = (char *)malloc(n + 2);
    if (!val) return 1;

    size_t p = 0;
    int is_header = 1;
    while (p < n) {
        size_t f = 0;
        for (;;) {
            size_t vl = 0;
            int term;
            if (p < n && buf[p] == '"') {
                p++;
                while (p < n) {
                    if (buf[p] == '"') {
                        if (p + 1 < n && buf[p + 1] == '"') {
                            val[vl++] = '"';
                            p += 2;
                        } else {
                            p++;
                            break;
                        }
                    } else {
                        val[vl++] = buf[p++];
                    }
                }
            } else {
                while (p < n && buf[p] != ',' && buf[p] != '\n') {
                    val[vl++] = buf[p++];
                }
            }
            if (p < n && buf[p] == ',') { p++; term = 0; }
            else if (p < n && buf[p] == '\n') { p++; term = 1; }
            else term = 2;
            val[vl] = '\0';

            if (is_header) {
                ensure(f);
                char *nm = (char *)malloc(vl + 1);
                if (!nm) return 1;
                memcpy(nm, val, vl + 1);
                cols[f].name = nm;
            } else {
                if (f < ncols) process(f, val, vl);
            }
            f++;
            if (term != 0) break;
        }
        is_header = 0;
    }

    for (size_t c = 0; c < ncols; c++) {
        Col *col = &cols[c];
        const char *name = col->name ? col->name : "";
        if (col->cnt == 0) {
            printf("%s: empty\n", name);
        } else if (col->isint) {
            printf("%s: int count=%lld min=%lld max=%lld sum=%lld\n",
                   name, col->cnt, col->min, col->max, col->sum);
        } else {
            printf("%s: text count=%lld maxlen=%lld\n",
                   name, col->cnt, col->maxlen);
        }
    }

    return 0;
}
```