This is a recursive-descent parser that follows the grammar directly. Division by zero sets a flag and yields 0 so evaluation continues, and a syntax error takes precedence over a division-by-zero error. I haven't compiled or run it.

```c
#include <stdio.h>
#include <string.h>

static const char *p;
static int err;
static int dz;

static void skip(void) {
    while (*p == ' ' || *p == '\t') p++;
}

static long long expr(void);

static long long primary(void) {
    skip();
    if (err) return 0;
    if (*p >= '0' && *p <= '9') {
        long long v = 0;
        while (*p >= '0' && *p <= '9') {
            v = v * 10 + (*p - '0');
            p++;
        }
        return v;
    }
    if (*p == '(') {
        p++;
        long long v = expr();
        if (err) return 0;
        skip();
        if (*p == ')') {
            p++;
        } else {
            err = 1;
        }
        return v;
    }
    err = 1;
    return 0;
}

static long long unary(void) {
    skip();
    if (err) return 0;
    if (*p == '-') {
        p++;
        long long v = unary();
        return (long long)(-(__int128)v);
    }
    return primary();
}

static long long term(void) {
    long long v = unary();
    for (;;) {
        if (err) return 0;
        skip();
        if (*p == '*' || *p == '/' || *p == '%') {
            char op = *p;
            p++;
            long long r = unary();
            if (err) return 0;
            if (op == '*') {
                v = (long long)((__int128)v * r);
            } else {
                if (r == 0) {
                    dz = 1;
                    v = 0;
                } else if (op == '/') {
                    v = v / r;
                } else {
                    v = v % r;
                }
            }
        } else {
            break;
        }
    }
    return v;
}

static long long expr(void) {
    long long v = term();
    for (;;) {
        if (err) return 0;
        skip();
        if (*p == '+' || *p == '-') {
            char op = *p;
            p++;
            long long r = term();
            if (err) return 0;
            if (op == '+')
                v = (long long)((__int128)v + r);
            else
                v = (long long)((__int128)v - r);
        } else {
            break;
        }
    }
    return v;
}

int main(void) {
    static char buf[1 << 16];
    while (fgets(buf, sizeof buf, stdin) != NULL) {
        size_t len = strlen(buf);
        if (len > 0 && buf[len - 1] == '\n') buf[len - 1] = '\0';
        p = buf;
        err = 0;
        dz = 0;
        long long v = expr();
        if (!err) {
            skip();
            if (*p != '\0') err = 1;
        }
        if (err) {
            printf("ERROR syntax\n");
        } else if (dz) {
            printf("ERROR division by zero\n");
        } else {
            printf("%lld\n", v);
        }
    }
    return 0;
}
```