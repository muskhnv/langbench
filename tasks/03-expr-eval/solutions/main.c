#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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

/* Parser state for one line. The expression is evaluated while parsing;
 * a syntax error aborts, a zero divisor only sets a flag (value 0) so that
 * syntax errors anywhere on the line still take precedence. */
static const char *s;
static size_t p, len;
static int syntax_err, div_zero;

/* Additions and multiplications go through uint64_t so that no signed
 * overflow (undefined behaviour) is possible even on garbage paths. */
static int64_t wrap_add(int64_t a, int64_t b) { return (int64_t)((uint64_t)a + (uint64_t)b); }
static int64_t wrap_sub(int64_t a, int64_t b) { return (int64_t)((uint64_t)a - (uint64_t)b); }
static int64_t wrap_mul(int64_t a, int64_t b) { return (int64_t)((uint64_t)a * (uint64_t)b); }

static void skip_ws(void) {
    while (p < len && (s[p] == ' ' || s[p] == '\t')) p++;
}

static int peek(void) {
    skip_ws();
    return p < len ? (unsigned char)s[p] : -1;
}

static int64_t expr(void);

static int64_t primary(void) {
    int c = peek();
    if (c >= '0' && c <= '9') {
        uint64_t v = 0;
        while (p < len && s[p] >= '0' && s[p] <= '9') {
            v = v * 10 + (uint64_t)(s[p] - '0');
            p++;
        }
        return (int64_t)v;
    }
    if (c == '(') {
        p++;
        int64_t v = expr();
        if (syntax_err) return 0;
        if (peek() != ')') {
            syntax_err = 1;
            return 0;
        }
        p++;
        return v;
    }
    syntax_err = 1;
    return 0;
}

static int64_t unary(void) {
    if (peek() == '-') {
        p++;
        int64_t v = unary();
        return wrap_sub(0, v);
    }
    return primary();
}

static int64_t term(void) {
    int64_t v = unary();
    while (!syntax_err) {
        int c = peek();
        if (c != '*' && c != '/' && c != '%') break;
        p++;
        int64_t r = unary();
        if (syntax_err) break;
        if (c == '*') v = wrap_mul(v, r);
        else if (r == 0) {
            div_zero = 1;
            v = 0;
        } else if (c == '/') v = v / r;
        else v = v % r;
    }
    return v;
}

static int64_t expr(void) {
    int64_t v = term();
    while (!syntax_err) {
        int c = peek();
        if (c != '+' && c != '-') break;
        p++;
        int64_t r = term();
        if (syntax_err) break;
        v = c == '+' ? wrap_add(v, r) : wrap_sub(v, r);
    }
    return v;
}

static void evaluate(const char *line, size_t n) {
    s = line;
    len = n;
    p = 0;
    syntax_err = div_zero = 0;
    int64_t v = expr();
    if (!syntax_err && peek() != -1) syntax_err = 1;
    if (syntax_err) puts("ERROR syntax");
    else if (div_zero) puts("ERROR division by zero");
    else printf("%lld\n", (long long)v);
}

int main(void) {
    size_t n;
    char *buf = read_all(&n);
    size_t pos = 0;
    while (pos < n) {
        char *nl = memchr(buf + pos, '\n', n - pos);
        size_t end = nl ? (size_t)(nl - buf) : n;
        evaluate(buf + pos, end - pos);
        pos = end + 1;
    }
    return 0;
}
