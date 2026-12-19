```c
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    long long l, r;
} Interval;

static int cmp(const void *a, const void *b) {
    const Interval *x = (const Interval *)a;
    const Interval *y = (const Interval *)b;
    if (x->l != y->l) return (x->l < y->l) ? -1 : 1;
    if (x->r != y->r) return (x->r < y->r) ? -1 : 1;
    return 0;
}

int main(void) {
    int n;
    if (scanf("%d", &n) != 1) {
        printf("0\n0\n");
        return 0;
    }
    Interval *a = NULL;
    if (n > 0) {
        a = malloc(sizeof(Interval) * (size_t)n);
        if (!a) return 1;
    }
    for (int i = 0; i < n; i++) {
        if (scanf("%lld %lld", &a[i].l, &a[i].r) != 2) {
            n = i;
            break;
        }
    }
    if (n > 1) qsort(a, (size_t)n, sizeof(Interval), cmp);

    Interval *m = NULL;
    if (n > 0) {
        m = malloc(sizeof(Interval) * (size_t)n);
        if (!m) return 1;
    }
    int cnt = 0;
    for (int i = 0; i < n; i++) {
        if (cnt > 0 && a[i].l <= m[cnt - 1].r) {
            if (a[i].r > m[cnt - 1].r) m[cnt - 1].r = a[i].r;
        } else {
            m[cnt++] = a[i];
        }
    }

    long long total = 0;
    for (int i = 0; i < cnt; i++) {
        total += m[i].r - m[i].l;
    }

    printf("%d\n", cnt);
    for (int i = 0; i < cnt; i++) {
        printf("%lld %lld\n", m[i].l, m[i].r);
    }
    printf("%lld\n", total);

    free(a);
    free(m);
    return 0;
}
```