Approach:

1. Read all intervals and sort them by left endpoint, using `qsort`.
2. Sweep through the sorted list, keeping the current merged interval `[cl, cr)`.
   - If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches, so extend `cr` to `max(cr, r)`.
   - Otherwise, close the current interval and start a new one.
3. Print the merged intervals, then the sum of their lengths.

Overflow checks:

- The total length is at most 2·10^18, which fits in a signed 64-bit integer (limit about 9.2·10^18).
- Each `r - l` is also at most 2·10^18, so it fits.
- The sort comparator compares values directly instead of subtracting them, so it cannot overflow.

When `n = 0`, the program prints `0` for the count and then `0` for the total length.

```c
#include <stdio.h>
#include <stdlib.h>

typedef struct { long long l, r; } Iv;

static int cmp(const void *a, const void *b) {
    const Iv *x = (const Iv *)a, *y = (const Iv *)b;
    if (x->l < y->l) return -1;
    if (x->l > y->l) return 1;
    if (x->r < y->r) return -1;
    if (x->r > y->r) return 1;
    return 0;
}

int main(void) {
    long long n;
    if (scanf("%lld", &n) != 1) n = 0;
    Iv *a = malloc(sizeof(Iv) * (size_t)(n > 0 ? n : 1));
    Iv *out = malloc(sizeof(Iv) * (size_t)(n > 0 ? n : 1));
    long long cnt = 0;
    for (long long i = 0; i < n; i++) {
        if (scanf("%lld %lld", &a[cnt].l, &a[cnt].r) != 2) break;
        cnt++;
    }
    n = cnt;
    qsort(a, (size_t)n, sizeof(Iv), cmp);
    long long m = 0;
    for (long long i = 0; i < n; i++) {
        if (m > 0 && a[i].l <= out[m - 1].r) {
            if (a[i].r > out[m - 1].r) out[m - 1].r = a[i].r;
        } else {
            out[m++] = a[i];
        }
    }
    long long total = 0;
    printf("%lld\n", m);
    for (long long i = 0; i < m; i++) {
        printf("%lld %lld\n", out[i].l, out[i].r);
        total += out[i].r - out[i].l;
    }
    printf("%lld\n", total);
    free(a);
    free(out);
    return 0;
}
```