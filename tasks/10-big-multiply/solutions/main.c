#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BASE 1000000000u /* 9 decimal digits per limb */

static char *read_all(size_t *len) {
    size_t cap = 1 << 16, n = 0;
    char *buf = malloc(cap + 1);
    size_t r;
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            buf = realloc(buf, cap + 1);
        }
    }
    buf[n] = '\0';
    *len = n;
    return buf;
}

typedef struct {
    int neg;
    uint32_t *limb; /* little-endian base 1e9 */
    size_t n;
} Big;

static int is_space(char c) { return c == ' ' || c == '\t' || c == '\n' || c == '\r'; }

/* Parses the next whitespace-separated token at *p as a signed decimal. */
static Big parse(char **p) {
    char *s = *p;
    while (is_space(*s)) s++;
    Big b = {0, NULL, 0};
    if (*s == '-') {
        b.neg = 1;
        s++;
    }
    char *e = s;
    while (*e >= '0' && *e <= '9') e++;
    size_t digits = (size_t)(e - s);
    b.n = (digits + 8) / 9;
    b.limb = calloc(b.n ? b.n : 1, sizeof *b.limb);
    /* fill limbs from the least significant end */
    size_t k = 0;
    for (char *end = e; end > s; k++) {
        char *beg = end - s > 9 ? end - 9 : s;
        uint32_t v = 0;
        for (char *c = beg; c < end; c++) v = v * 10 + (uint32_t)(*c - '0');
        b.limb[k] = v;
        end = beg;
    }
    *p = e;
    return b;
}

int main(void) {
    size_t len;
    char *p = read_all(&len);
    Big a = parse(&p), b = parse(&p);

    size_t rn = a.n + b.n;
    uint32_t *r = calloc(rn, sizeof *r);
    for (size_t i = 0; i < a.n; i++) {
        uint64_t carry = 0, x = a.limb[i];
        if (x == 0) continue;
        for (size_t j = 0; j < b.n; j++) {
            uint64_t cur = r[i + j] + x * b.limb[j] + carry; /* < 1e18 + 2e9 */
            r[i + j] = (uint32_t)(cur % BASE);
            carry = cur / BASE;
        }
        for (size_t k = i + b.n; carry; k++) {
            uint64_t cur = r[k] + carry;
            r[k] = (uint32_t)(cur % BASE);
            carry = cur / BASE;
        }
    }

    while (rn > 1 && r[rn - 1] == 0) rn--;
    int zero = rn == 1 && r[0] == 0;
    if (!zero && a.neg != b.neg) putchar('-');
    printf("%u", r[rn - 1]);
    for (size_t i = rn - 1; i-- > 0;) printf("%09u", r[i]);
    putchar('\n');
    return 0;
}
