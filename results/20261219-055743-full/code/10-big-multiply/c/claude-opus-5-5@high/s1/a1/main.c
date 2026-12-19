#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <ctype.h>

#define BASE 1000000000ULL

static char buf1[40100], buf2[40100];

static int parse(char *s, uint64_t **out, int *neg) {
    size_t n = strlen(s);
    while (n > 0 && isspace((unsigned char)s[n-1])) s[--n] = 0;
    while (*s && isspace((unsigned char)*s)) { s++; n--; }
    *neg = 0;
    if (*s == '-') { *neg = 1; s++; n--; }
    int len = (int)((n + 8) / 9);
    if (len == 0) len = 1;
    uint64_t *a = calloc(len, sizeof(uint64_t));
    int idx = 0;
    long end = (long)n;
    while (end > 0) {
        long start = end - 9;
        if (start < 0) start = 0;
        uint64_t v = 0;
        for (long k = start; k < end; k++) v = v * 10 + (s[k] - '0');
        a[idx++] = v;
        end = start;
    }
    *out = a;
    return len;
}

int main(void) {
    if (!fgets(buf1, sizeof buf1, stdin)) return 0;
    if (!fgets(buf2, sizeof buf2, stdin)) return 0;
    uint64_t *a, *b;
    int na, nb, sa, sb;
    na = parse(buf1, &a, &sa);
    nb = parse(buf2, &b, &sb);
    int nr = na + nb + 1;
    uint64_t *r = calloc(nr, sizeof(uint64_t));
    for (int i = 0; i < na; i++) {
        uint64_t carry = 0, ai = a[i];
        if (ai == 0) continue;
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
    int zero = (top == 0 && r[0] == 0);
    if (!zero && (sa ^ sb)) putchar('-');
    printf("%llu", (unsigned long long)r[top]);
    for (int i = top - 1; i >= 0; i--) printf("%09llu", (unsigned long long)r[i]);
    putchar('\n');
    return 0;
}
