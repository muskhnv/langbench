## Approach

Schoolbook multiplication is fast enough here, as long as the numbers are stored in base 10^9 limbs rather than single digits. With 20 000 digits each, that is about 2 223 limbs per operand, so roughly 5 million limb multiplications.

- **Parsing:** Read each number as a string, detect a leading `-`, and split the digits into little-endian base-10^9 limbs.
- **Multiplication:** For each pair of limbs, add `a[i]*b[j] + res[i+j] + carry` into a 64-bit accumulator. That sum stays below about 10^18 + 2·10^9, so it cannot overflow, and the carry is propagated immediately.
- **Sign:** The result is negative only if the signs differ and the product is nonzero.
- **Output:** Strip leading zero limbs. Print the top limb without padding and the remaining limbs zero-padded to 9 digits. A zero product prints as `0` with no sign.

## Solution

```c
#include <stdio.h>
#include <string.h>

#define BASE 1000000000ULL

static char A[30010], B[30010];
static unsigned long long da[3000], db[3000], res[6100];

static void parse(const char *s, int *neg, unsigned long long *d, int *n) {
    if (*s == '-') {
        *neg = 1;
        s++;
    } else {
        *neg = 0;
    }
    int L = (int)strlen(s);
    int cnt = (L + 8) / 9;
    *n = cnt;
    for (int k = 0; k < cnt; k++) {
        int end = L - 9 * k;
        int start = end - 9;
        if (start < 0) start = 0;
        unsigned long long val = 0;
        for (int p = start; p < end; p++) {
            val = val * 10 + (unsigned long long)(s[p] - '0');
        }
        d[k] = val;
    }
}

int main(void) {
    if (scanf("%30000s", A) != 1) return 0;
    if (scanf("%30000s", B) != 1) return 0;

    int na, nb, nega, negb;
    parse(A, &nega, da, &na);
    parse(B, &negb, db, &nb);

    int rn = na + nb;
    for (int i = 0; i < rn; i++) res[i] = 0;

    for (int i = 0; i < na; i++) {
        unsigned long long carry = 0;
        unsigned long long ai = da[i];
        for (int j = 0; j < nb; j++) {
            unsigned long long cur = res[i + j] + ai * db[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + nb] = carry;
    }

    int top = rn;
    while (top > 1 && res[top - 1] == 0) top--;

    int neg = (nega != negb);
    if (top == 1 && res[0] == 0) neg = 0;

    if (neg) putchar('-');
    printf("%llu", res[top - 1]);
    for (int k = top - 2; k >= 0; k--) {
        printf("%09llu", res[k]);
    }
    putchar('\n');
    return 0;
}
```