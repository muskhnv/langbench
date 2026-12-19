```c
#include <stdio.h>
#include <stdlib.h>

static const char *p, *e;
static int syn, dz;

static int peekc(void) {
    return p < e ? (unsigned char)*p : -1;
}

static void skipws(void) {
    while (p < e && (*p == ' ' || *p == '\t')) p++;
}

static long long expr(void);

static long long primary(void) {
    skipws();
    int c = peekc();
    if (c >= '0' && c <= '9') {
        long long v = 0;
        while (p < e && *p >= '0' && *p <= '9') {
            v = v * 10 + (*p - '0');
            p++;
        }
        return v;
    }
    if (c == '(') {
        p++;
        long long v = expr();
        if (syn) return 0;
        skipws();
        if (peekc() == ')') {
            p++;
        } else {
            syn = 1;
        }
        return v;
    }
    syn = 1;
    return 0;
}

static long long unary(void) {
    skipws();
    if (peekc() == '-') {
        p++;
        long long v = unary();
        return -v;
    }
    return primary();
}

static long long term(void) {
    long long v = unary();
    for (;;) {
        if (syn) return v;
        skipws();
        int c = peekc();
        if (c == '*' || c == '/' || c == '%') {
            p++;
            long long w = unary();
            if (syn) return 0;
            if (c == '*') {
                v = v * w;
            } else if (c == '/') {
                if (w == 0) { dz = 1; v = 0; }
                else v = v / w;
            } else {
                if (w == 0) { dz = 1; v = 0; }
                else v = v % w;
            }
        } else {
            return v;
        }
    }
}

static long long expr(void) {
    long long v = term();
    for (;;) {
        if (syn) return v;
        skipws();
        int c = peekc();
        if (c == '+' || c == '-') {
            p++;
            long long w = term();
            if (syn) return 0;
            if (c == '+') v = v + w;
            else v = v - w;
        } else {
            return v;
        }
    }
}

static void process(const char *buf, size_t len) {
    p = buf;
    e = buf + len;
    syn = 0;
    dz = 0;
    long long v = expr();
    if (!syn) {
        skipws();
        if (p != e) syn = 1;
    }
    if (syn) {
        printf("ERROR syntax\n");
    } else if (dz) {
        printf("ERROR division by zero\n");
    } else {
        printf("%lld\n", v);
    }
}

int main(void) {
    size_t cap = 16384, len = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;
    int ch;
    int pending = 0;
    while ((ch = getchar()) != EOF) {
        if (ch == '\n') {
            process(buf, len);
            len = 0;
            pending = 0;
        } else {
            if (len + 1 >= cap) {
                cap *= 2;
                char *nb = realloc(buf, cap);
                if (!nb) { free(buf); return 1; }
                buf = nb;
            }
            buf[len++] = (char)ch;
            pending = 1;
        }
    }
    if (pending) {
        process(buf, len);
    }
    free(buf);
    return 0;
}
```