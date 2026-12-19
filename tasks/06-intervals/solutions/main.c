#include <stdio.h>
#include <stdlib.h>

typedef struct { long long l, r; } Iv;

static int cmp(const void *a, const void *b) {
    const Iv *x = a, *y = b;
    if (x->l != y->l) return x->l < y->l ? -1 : 1;
    if (x->r != y->r) return x->r < y->r ? -1 : 1;
    return 0;
}

int main(void) {
    long n = 0;
    if (scanf("%ld", &n) != 1) return 0;
    Iv *a = malloc(sizeof(Iv) * (size_t)(n > 0 ? n : 1));
    for (long i = 0; i < n; i++) scanf("%lld %lld", &a[i].l, &a[i].r);
    qsort(a, (size_t)n, sizeof(Iv), cmp);
    long k = 0;
    for (long i = 0; i < n; i++) {
        if (k > 0 && a[i].l <= a[k - 1].r) {
            if (a[i].r > a[k - 1].r) a[k - 1].r = a[i].r;
        } else {
            a[k++] = a[i];
        }
    }
    long long total = 0;
    printf("%ld\n", k);
    for (long i = 0; i < k; i++) {
        printf("%lld %lld\n", a[i].l, a[i].r);
        total += a[i].r - a[i].l;
    }
    printf("%lld\n", total);
    free(a);
    return 0;
}
