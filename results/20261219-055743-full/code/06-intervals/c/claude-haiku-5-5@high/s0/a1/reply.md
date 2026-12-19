The approach: sort the intervals by left endpoint, then sweep once, extending the current merged interval whenever the next one starts at or before its right end (this also merges touching intervals like `[1,3)` and `[3,5)`). The union length is the sum of the merged lengths, which stays below about 2·10¹⁸ and fits in `long long`.

```c
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    long long l, r;
} Interval;

static int cmp(const void *a, const void *b) {
    const Interval *x = (const Interval *)a;
    const Interval *y = (const Interval *)b;
    if (x->l < y->l) return -1;
    if (x->l > y->l) return 1;
    if (x->r < y->r) return -1;
    if (x->r > y->r) return 1;
    return 0;
}

int main(void) {
    long long n;
    if (scanf("%lld", &n) != 1) {
        printf("0\n0\n");
        return 0;
    }
    Interval *a = NULL;
    if (n > 0) {
        a = (Interval *)malloc(sizeof(Interval) * (size_t)n);
        if (!a) return 1;
    }
    for (long long i = 0; i < n; i++) {
        if (scanf("%lld %lld", &a[i].l, &a[i].r) != 2) {
            n = i;
            break;
        }
    }
    if (n > 0) qsort(a, (size_t)n, sizeof(Interval), cmp);

    Interval *m = NULL;
    if (n > 0) {
        m = (Interval *)malloc(sizeof(Interval) * (size_t)n);
        if (!m) return 1;
    }
    long long cnt = 0;
    for (long long i = 0; i < n; i++) {
        if (cnt > 0 && a[i].l <= m[cnt - 1].r) {
            if (a[i].r > m[cnt - 1].r) m[cnt - 1].r = a[i].r;
        } else {
            m[cnt].l = a[i].l;
            m[cnt].r = a[i].r;
            cnt++;
        }
    }

    long long total = 0;
    for (long long i = 0; i < cnt; i++) {
        total += m[i].r - m[i].l;
    }

    printf("%lld\n", cnt);
    for (long long i = 0; i < cnt; i++) {
        printf("%lld %lld\n", m[i].l, m[i].r);
    }
    printf("%lld\n", total);

    free(a);
    free(m);
    return 0;
}
```