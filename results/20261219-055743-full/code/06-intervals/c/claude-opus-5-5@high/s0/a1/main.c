#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { long long l, r; } Iv;

static char *buf;
static size_t blen, bpos;

static long long readll(void) {
    while (bpos < blen && buf[bpos] != '-' && (buf[bpos] < '0' || buf[bpos] > '9')) bpos++;
    int neg = 0;
    if (bpos < blen && buf[bpos] == '-') { neg = 1; bpos++; }
    unsigned long long v = 0;
    while (bpos < blen && buf[bpos] >= '0' && buf[bpos] <= '9') {
        v = v * 10 + (unsigned long long)(buf[bpos] - '0');
        bpos++;
    }
    return neg ? -(long long)v : (long long)v;
}

static int cmp(const void *a, const void *b) {
    const Iv *x = a, *y = b;
    if (x->l < y->l) return -1;
    if (x->l > y->l) return 1;
    if (x->r > y->r) return -1;
    if (x->r < y->r) return 1;
    return 0;
}

int main(void) {
    size_t cap = 1 << 20;
    buf = malloc(cap);
    blen = 0;
    size_t k;
    while ((k = fread(buf + blen, 1, cap - blen, stdin)) > 0) {
        blen += k;
        if (blen == cap) { cap *= 2; buf = realloc(buf, cap); }
    }
    bpos = 0;
    long long n = readll();
    if (n < 0) n = 0;
    Iv *a = malloc(sizeof(Iv) * (n > 0 ? n : 1));
    for (long long i = 0; i < n; i++) { a[i].l = readll(); a[i].r = readll(); }
    qsort(a, n, sizeof(Iv), cmp);
    Iv *res = malloc(sizeof(Iv) * (n > 0 ? n : 1));
    long long m = 0;
    for (long long i = 0; i < n; i++) {
        if (m > 0 && a[i].l <= res[m-1].r) {
            if (a[i].r > res[m-1].r) res[m-1].r = a[i].r;
        } else {
            res[m++] = a[i];
        }
    }
    size_t ocap = (size_t)(m + 2) * 48 + 64;
    char *out = malloc(ocap);
    size_t op = 0;
    op += sprintf(out + op, "%lld\n", m);
    long long total = 0;
    for (long long i = 0; i < m; i++) {
        op += sprintf(out + op, "%lld %lld\n", res[i].l, res[i].r);
        total += res[i].r - res[i].l;
    }
    op += sprintf(out + op, "%lld\n", total);
    fwrite(out, 1, op, stdout);
    return 0;
}
