The approach is schoolbook multiplication on base-10^9 limbs, with carries propagated row by row.

1. **Parsing.** Each number is read as a string. A leading `-` is stripped and recorded as the sign. The digits are split into base-10^9 limbs, least significant first. 20 000 digits gives at most about 2 223 limbs.

2. **Multiplication.** For each pair of limbs, compute `cur = res[i+j] + a[i]*b[j] + carry`. Store `cur % 10^9` and carry `cur / 10^9` forward. The largest value is about 10^9 + 10^18 + 10^9, which fits in a `uint64_t`. Carrying inside each row means accumulated sums never overflow. That is roughly 5 million limb multiplications, which is fast.

3. **Output.** Leading zero limbs are trimmed. A `-` is printed only if the signs differ and the result is nonzero, so `-0` never appears. The top limb is printed as is, and every lower limb is padded to 9 digits.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define BASE 1000000000ULL

static char sa[20100], sb[20100];

static int parse(const char *s, uint64_t *out, int *neg) {
    *neg = 0;
    if (*s == '-') { *neg = 1; s++; }
    int len = (int)strlen(s);
    int n = 0;
    for (int end = len; end > 0; end -= 9) {
        int start = end - 9; if (start < 0) start = 0;
        uint64_t v = 0;
        for (int k = start; k < end; k++) v = v * 10 + (uint64_t)(s[k] - '0');
        out[n++] = v;
    }
    return n;
}

int main(void) {
    if (scanf("%20050s", sa) != 1) return 0;
    if (scanf("%20050s", sb) != 1) return 0;
    static uint64_t a[2300], b[2300], r[4700];
    int na, nb, ga, gb;
    na = parse(sa, a, &ga);
    nb = parse(sb, b, &gb);
    memset(r, 0, sizeof(r));
    for (int i = 0; i < na; i++) {
        uint64_t carry = 0, ai = a[i];
        if (ai == 0) continue;
        for (int j = 0; j < nb; j++) {
            uint64_t cur = r[i + j] + ai * b[j] + carry;
            r[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        int k = i + nb;
        while (carry) {
            uint64_t cur = r[k] + carry;
            r[k] = cur % BASE;
            carry = cur / BASE;
            k++;
        }
    }
    int n = na + nb;
    while (n > 1 && r[n - 1] == 0) n--;
    int zero = (n == 1 && r[0] == 0);
    char *buf = malloc((size_t)n * 9 + 16);
    int p = 0;
    if (!zero && (ga ^ gb)) buf[p++] = '-';
    p += sprintf(buf + p, "%llu", (unsigned long long)r[n - 1]);
    for (int i = n - 2; i >= 0; i--) p += sprintf(buf + p, "%09llu", (unsigned long long)r[i]);
    buf[p++] = '\n';
    fwrite(buf, 1, p, stdout);
    free(buf);
    return 0;
}
```