The approach is schoolbook multiplication on base 10⁹ limbs.

1. **Parsing.** Strip whitespace from each line and record a leading `-`. Then split the digits from the right into 9-digit chunks, stored least-significant first.

2. **Multiplication.** Each number has at most about 2,223 limbs, so the full O(n·m) product is roughly 5 million limb multiplications, which is fast.
   - For each limb `a[i]`, I add `a[i]·b[j]` into `res[i+j]` and propagate the carry within that row.
   - Every intermediate value is below 10⁹ + 10¹⁸ + 10⁹, so it fits in an unsigned 64-bit integer.

3. **Output.**
   - Trim leading zero limbs.
   - If the result is zero, print `0` with no sign.
   - Otherwise print the sign when exactly one input is negative.
   - Print the top limb normally and every lower limb zero-padded to 9 digits.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <ctype.h>

#define BASE 1000000000ULL

static char buf[100000];

static int parse(uint64_t **out, int *neg) {
    if (!fgets(buf, sizeof buf, stdin)) buf[0] = 0;
    char *s = buf;
    while (*s && isspace((unsigned char)*s)) s++;
    *neg = 0;
    if (*s == '-') { *neg = 1; s++; }
    int len = 0;
    while (isdigit((unsigned char)s[len])) len++;
    if (len == 0) { s = "0"; len = 1; }
    int n = (len + 8) / 9;
    uint64_t *a = calloc(n, sizeof(uint64_t));
    int idx = 0;
    for (int end = len; end > 0; end -= 9) {
        int start = end - 9; if (start < 0) start = 0;
        uint64_t v = 0;
        for (int k = start; k < end; k++) v = v * 10 + (s[k] - '0');
        a[idx++] = v;
    }
    *out = a;
    return n;
}

int main(void) {
    uint64_t *a, *b;
    int na_neg, nb_neg;
    int na = parse(&a, &na_neg);
    int nb = parse(&b, &nb_neg);
    int nr = na + nb + 1;
    uint64_t *r = calloc(nr, sizeof(uint64_t));
    for (int i = 0; i < na; i++) {
        uint64_t ai = a[i];
        if (!ai) continue;
        uint64_t carry = 0;
        int j;
        for (j = 0; j < nb; j++) {
            uint64_t cur = r[i + j] + ai * b[j] + carry;
            r[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        int k = i + j;
        while (carry) {
            uint64_t cur = r[k] + carry;
            r[k] = cur % BASE;
            carry = cur / BASE;
            k++;
        }
    }
    int top = nr - 1;
    while (top > 0 && r[top] == 0) top--;
    if (top == 0 && r[0] == 0) { printf("0\n"); return 0; }
    if (na_neg != nb_neg) putchar('-');
    printf("%llu", (unsigned long long)r[top]);
    for (int i = top - 1; i >= 0; i--) printf("%09llu", (unsigned long long)r[i]);
    putchar('\n');
    return 0;
}
```