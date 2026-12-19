The approach is to sort the intervals and sweep them once, merging as we go.

1. **Sort** the intervals by their left endpoint `l`. When two intervals have the same `l`, the one with the larger `r` comes first, but any tie order gives the same result.
2. **Sweep** through the sorted list while keeping a current merged interval `[cl, cr)`.
   - If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches the current one. In that case we extend `cr` to `max(cr, r)`.
   - Otherwise there is a gap. We save the current interval and start a new one.
3. **Total length:** add up `r - l` over the merged intervals. The largest possible union is `[-10^18, 10^18)`, which has length `2·10^18`. That is below the 64-bit signed limit of about `9.22·10^18`, so `long long` is enough and cannot overflow.
4. **Edge case:** when `n = 0`, the program prints `0` for the count and `0` for the total length.

Input and output go through `fread`/`fwrite` buffers so that 200 000 lines are handled quickly. Sorting costs O(n log n) and the sweep is O(n).

```c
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
```