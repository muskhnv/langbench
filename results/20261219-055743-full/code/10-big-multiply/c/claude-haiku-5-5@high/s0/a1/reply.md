The approach is schoolbook multiplication in base 10^9. Each number is split into little-endian limbs of nine decimal digits, so the 20,000-digit worst case is about 2,223 × 2,223 ≈ 5 million limb multiplications. Carries are propagated within each row, and the sign is negative only when the operand signs differ and the product is non-zero. The output strips leading zero limbs and prints `0` if the product is zero.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define BASE 1000000000ULL

static char bufA[20010], bufB[20010];

/* Convert digit string (no sign) into little-endian base-1e9 limbs. */
static uint64_t *toLimbs(const char *s, size_t *outn) {
    size_t len = strlen(s);
    size_t n = (len + 8) / 9;
    uint64_t *limbs = calloc(n ? n : 1, sizeof(uint64_t));
    for (size_t i = 0; i < n; i++) {
        /* chunk i covers digits from the end */
        long end = (long)len - (long)(i * 9);      /* exclusive */
        long start = end - 9;
        if (start < 0) start = 0;
        uint64_t v = 0;
        for (long k = start; k < end; k++) {
            v = v * 10 + (uint64_t)(s[k] - '0');
        }
        limbs[i] = v;
    }
    *outn = n;
    return limbs;
}

int main(void) {
    if (scanf("%20005s", bufA) != 1) return 0;
    if (scanf("%20005s", bufB) != 1) return 0;

    int negA = 0, negB = 0;
    char *a = bufA, *b = bufB;
    if (a[0] == '-') { negA = 1; a++; }
    else if (a[0] == '+') { a++; }
    if (b[0] == '-') { negB = 1; b++; }
    else if (b[0] == '+') { b++; }

    size_t na, nb;
    uint64_t *A = toLimbs(a, &na);
    uint64_t *B = toLimbs(b, &nb);

    size_t nr = na + nb;
    uint64_t *R = calloc(nr + 1, sizeof(uint64_t));

    for (size_t i = 0; i < na; i++) {
        uint64_t carry = 0;
        uint64_t ai = A[i];
        if (ai == 0) {
            R[i + nb] = 0;
            continue;
        }
        for (size_t j = 0; j < nb; j++) {
            uint64_t cur = R[i + j] + ai * B[j] + carry;
            R[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        /* R[i+nb] is untouched so far */
        R[i + nb] = carry;
    }

    /* strip leading zeros */
    long top = (long)nr - 1;
    while (top > 0 && R[top] == 0) top--;

    int isZero = (top == 0 && R[0] == 0);

    if (isZero) {
        printf("0\n");
    } else {
        int neg = (negA != negB);
        char *out = malloc((size_t)(top + 1) * 9 + 4);
        size_t pos = 0;
        if (neg) out[pos++] = '-';
        pos += sprintf(out + pos, "%llu", (unsigned long long)R[top]);
        for (long i = top - 1; i >= 0; i--) {
            pos += sprintf(out + pos, "%09llu", (unsigned long long)R[i]);
        }
        out[pos++] = '\n';
        out[pos] = '\0';
        fputs(out, stdout);
        free(out);
    }

    free(A);
    free(B);
    free(R);
    return 0;
}
```