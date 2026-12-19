#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *stk_c;
static long *stk_col;

static void process(const char *s, long n) {
    if (n > 0 && s[n-1] == '\r') n--;
    long top = 0;
    int instr = 0;
    long strcol = 0;
    for (long i = 0; i < n; i++) {
        char c = s[i];
        if (instr) {
            if (c == '\\') { i++; continue; }
            if (c == '"') instr = 0;
            continue;
        }
        if (c == '"') { instr = 1; strcol = i + 1; continue; }
        if (c == '(' || c == '[' || c == '{') {
            stk_c[top] = c; stk_col[top] = i + 1; top++;
            continue;
        }
        if (c == ')' || c == ']' || c == '}') {
            char want = c == ')' ? '(' : (c == ']' ? '[' : '{');
            if (top == 0 || stk_c[top-1] != want) {
                printf("ERR %ld unexpected %c\n", i + 1, c);
                return;
            }
            top--;
        }
    }
    if (instr) { printf("ERR %ld unterminated string\n", strcol); return; }
    if (top > 0) { printf("ERR %ld unclosed %c\n", stk_col[0], stk_c[0]); return; }
    printf("OK\n");
}

int main(void) {
    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap);
    size_t r;
    while ((r = fread(buf + len, 1, cap - len, stdin)) > 0) {
        len += r;
        if (len == cap) { cap *= 2; buf = realloc(buf, cap); }
    }
    stk_c = malloc(len + 1);
    stk_col = malloc((len + 1) * sizeof(long));
    size_t start = 0;
    for (size_t i = 0; i < len; i++) {
        if (buf[i] == '\n') {
            process(buf + start, (long)(i - start));
            start = i + 1;
        }
    }
    if (start < len) process(buf + start, (long)(len - start));
    return 0;
}
