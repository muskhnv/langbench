This uses schoolbook multiplication on base-1e9 limbs. With at most about 2,223 limbs per operand, that is roughly 5 million multiply-adds, which runs well within limits. Each row is carried immediately so the 64-bit accumulators never overflow. The sign is applied only when the product is nonzero.

```c
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#define BASE 1000000000ULL

static char buf1[30000], buf2[30000];

/* parse decimal string (without sign) into base-1e9 limbs, little endian */
static unsigned long long *parse(const char *s, size_t *cnt) {
    size_t len = strlen(s);
    size_t n = (len + 8) / 9;
    unsigned long long *a = calloc(n ? n : 1, sizeof(unsigned long long));
    for (size_t k = 0; k < n; k++) {
        long long end = (long long)len - (long long)(9 * k);
        long long start = end - 9;
        if (start < 0) start = 0;
        unsigned long long v = 0;
        for (long long p = start; p < end; p++) {
            v = v * 10 + (unsigned long long)(s[p] - '0');
        }
        a[k] = v;
    }
    *cnt = n;
    return a;
}

int main(void) {
    if (scanf("%29999s", buf1) != 1) return 0;
    if (scanf("%29999s", buf2) != 1) return 0;

    int neg1 = (buf1[0] == '-');
    int neg2 = (buf2[0] == '-');
    const char *s1 = neg1 ? buf1 + 1 : buf1;
    const char *s2 = neg2 ? buf2 + 1 : buf2;

    size_t na, nb;
    unsigned long long *a = parse(s1, &na);
    unsigned long long *b = parse(s2, &nb);

    size_t nr = na + nb;
    unsigned long long *res = calloc(nr, sizeof(unsigned long long));

    for (size_t i = 0; i < na; i++) {
        unsigned long long carry = 0;
        unsigned long long ai = a[i];
        for (size_t j = 0; j < nb; j++) {
            unsigned long long cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + nb] = carry;
    }

    /* find highest nonzero limb */
    long long top = (long long)nr - 1;
    while (top >= 0 && res[top] == 0) top--;

    if (top < 0) {
        printf("0\n");
    } else {
        int negative = (neg1 != neg2);
        if (negative) putchar('-');
        printf("%llu", res[top]);
        for (long long i = top - 1; i >= 0; i--) {
            printf("%09llu", res[i]);
        }
        putchar('\n');
    }

    free(a);
    free(b);
    free(res);
    return 0;
}
```