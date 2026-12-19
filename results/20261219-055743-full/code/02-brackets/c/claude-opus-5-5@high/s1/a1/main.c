#include <stdio.h>
#include <stdlib.h>

static char *buf;
static size_t cap;
static char *stc;
static long *stp;

static void process(size_t n) {
    if (n > 0 && buf[n-1] == '\r') n--;
    size_t sp = 0;
    int instr = 0;
    long strcol = 0;
    for (size_t i = 0; i < n; i++) {
        char c = buf[i];
        long col = (long)i + 1;
        if (instr) {
            if (c == '\\') {
                if (i + 1 < n) i++;
            } else if (c == '"') {
                instr = 0;
            }
            continue;
        }
        if (c == '"') { instr = 1; strcol = col; continue; }
        if (c == '(' || c == '[' || c == '{') {
            stc[sp] = c; stp[sp] = col; sp++;
        } else if (c == ')' || c == ']' || c == '}') {
            char o = c == ')' ? '(' : (c == ']' ? '[' : '{');
            if (sp == 0 || stc[sp-1] != o) {
                printf("ERR %ld unexpected %c\n", col, c);
                return;
            }
            sp--;
        }
    }
    if (instr) { printf("ERR %ld unterminated string\n", strcol); return; }
    if (sp > 0) { printf("ERR %ld unclosed %c\n", stp[0], stc[0]); return; }
    printf("OK\n");
}

int main(void) {
    cap = 1 << 16;
    buf = malloc(cap);
    stc = malloc(cap);
    stp = malloc(cap * sizeof(long));
    size_t n = 0;
    int c;
    int pending = 0;
    while ((c = getchar()) != EOF) {
        if (c == '\n') {
            process(n);
            n = 0;
            pending = 0;
        } else {
            if (n + 1 >= cap) {
                cap *= 2;
                buf = realloc(buf, cap);
                stc = realloc(stc, cap);
                stp = realloc(stp, cap * sizeof(long));
            }
            buf[n++] = (char)c;
            pending = 1;
        }
    }
    if (pending) process(n);
    return 0;
}
