Approach: sort the intervals by left endpoint, then sweep through them once.

- Start a run with the first interval.
- If the next interval's `l` is at most the current run's `r`, it overlaps or touches, so extend `r` to the larger of the two right ends.
- Otherwise, close the current run and start a new one.
- The union length is the sum of `r - l` over the merged runs. It is at most 2·10^18, which fits in a signed 64-bit integer.

Implementation notes:

- The comparator compares with `<` and `>` rather than subtracting, so it cannot overflow.
- Input is read with a custom buffered parser, since there can be up to 200 000 lines.
- When `n = 0`, the program prints `0` followed by a total of `0`.

```c
#include <stdio.h>
#include <stdlib.h>

typedef struct { long long l, r; } Iv;

static int cmp(const void *a, const void *b) {
    const Iv *x = a, *y = b;
    if (x->l < y->l) return -1;
    if (x->l > y->l) return 1;
    if (x->r < y->r) return -1;
    if (x->r > y->r) return 1;
    return 0;
}

static char buf[1 << 16];
static size_t blen = 0, bpos = 0;

static int gc(void) {
    if (bpos == blen) {
        blen = fread(buf, 1, sizeof(buf), stdin);
        bpos = 0;
        if (blen == 0) return -1;
    }
    return buf[bpos++];
}

static int readll(long long *out) {
    int c = gc();
    while (c != -1 && c != '-' && (c < '0' || c > '9')) c = gc();
    if (c == -1) return 0;
    int neg = 0;
    if (c == '-') { neg = 1; c = gc(); }
    unsigned long long v = 0;
    while (c >= '0' && c <= '9') { v = v * 10 + (c - '0'); c = gc(); }
    *out = neg ? -(long long)v : (long long)v;
    return 1;
}

int main(void) {
    long long n = 0;
    if (!readll(&n)) n = 0;
    Iv *a = malloc(sizeof(Iv) * (n > 0 ? n : 1));
    long long cnt = 0;
    for (long long i = 0; i < n; i++) {
        long long l, r;
        if (!readll(&l) || !readll(&r)) break;
        a[cnt].l = l; a[cnt].r = r; cnt++;
    }
    qsort(a, cnt, sizeof(Iv), cmp);
    Iv *res = malloc(sizeof(Iv) * (cnt > 0 ? cnt : 1));
    long long m = 0;
    for (long long i = 0; i < cnt; i++) {
        if (m > 0 && a[i].l <= res[m - 1].r) {
            if (a[i].r > res[m - 1].r) res[m - 1].r = a[i].r;
        } else {
            res[m++] = a[i];
        }
    }
    long long total = 0;
    printf("%lld\n", m);
    for (long long i = 0; i < m; i++) {
        printf("%lld %lld\n", res[i].l, res[i].r);
        total += res[i].r - res[i].l;
    }
    printf("%lld\n", total);
    free(a); free(res);
    return 0;
}
```