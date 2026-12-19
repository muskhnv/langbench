```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *p, *e;
static int synerr, divz;

static void skip_ws(void) {
    while (p < e && (*p == ' ' || *p == '\t')) p++;
}

static __int128 parse_expr(void);

static __int128 parse_primary(void) {
    skip_ws();
    if (p < e && *p >= '0' && *p <= '9') {
        __int128 v = 0;
        while (p < e && *p >= '0' && *p <= '9') {
            int d = *p - '0';
            if (v < (__int128)2000000000000000000LL) {
                v = v * 10 + d;
            }
            p++;
        }
        return v;
    }
    if (p < e && *p == '(') {
        p++;
        __int128 v = parse_expr();
        if (synerr) return 0;
        skip_ws();
        if (p < e && *p == ')') {
            p++;
            return v;
        }
        synerr = 1;
        return 0;
    }
    synerr = 1;
    return 0;
}

static __int128 parse_unary(void) {
    skip_ws();
    if (p < e && *p == '-') {
        p++;
        __int128 v = parse_unary();
        if (synerr) return 0;
        return -v;
    }
    return parse_primary();
}

static __int128 parse_term(void) {
    __int128 v = parse_unary();
    if (synerr) return 0;
    for (;;) {
        skip_ws();
        if (p < e && (*p == '*' || *p == '/' || *p == '%')) {
            char op = *p++;
            __int128 r = parse_unary();
            if (synerr) return 0;
            if (op == '*') {
                v = v * r;
            } else {
                if (r == 0) {
                    divz = 1;
                    v = 0;
                } else {
                    if (op == '/') v = v / r;
                    else v = v % r;
                }
            }
        } else {
            break;
        }
    }
    return v;
}

static __int128 parse_expr(void) {
    __int128 v = parse_term();
    if (synerr) return 0;
    for (;;) {
        skip_ws();
        if (p < e && (*p == '+' || *p == '-')) {
            char op = *p++;
            __int128 r = parse_term();
            if (synerr) return 0;
            if (op == '+') v = v + r;
            else v = v - r;
        } else {
            break;
        }
    }
    return v;
}

int main(void) {
    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap);
    if (!buf) return 0;
    for (;;) {
        if (len == cap) {
            cap *= 2;
            char *nb = realloc(buf, cap);
            if (!nb) { free(buf); return 0; }
            buf = nb;
        }
        size_t r = fread(buf + len, 1, cap - len, stdin);
        if (r == 0) break;
        len += r;
    }

    size_t start = 0;
    while (start < len) {
        size_t end = start;
        while (end < len && buf[end] != '\n') end++;

        p = buf + start;
        e = buf + end;
        synerr = 0;
        divz = 0;

        __int128 v = parse_expr();
        if (!synerr) {
            skip_ws();
            if (p != e) synerr = 1;
        }

        if (synerr) {
            printf("ERROR syntax\n");
        } else if (divz) {
            printf("ERROR division by zero\n");
        } else {
            printf("%lld\n", (long long)v);
        }

        start = end + 1;
    }

    free(buf);
    return 0;
}
```