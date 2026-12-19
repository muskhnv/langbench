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
