#include <stdio.h>
#include <stdlib.h>

static char *buf;
static size_t cap;
static char *stk;
static int *scol;

static void process(size_t n) {
    int sp = 0;
    int instr = 0, strcol = 0;
    for (size_t i = 0; i < n; i++) {
        char c = buf[i];
        int col = (int)i + 1;
        if (instr) {
            if (c == '\\') {
                if (i + 1 < n) i++;
            } else if (c == '"') {
                instr = 0;
            }
            continue;
        }
        if (c == '"') {
            instr = 1;
            strcol = col;
        } else if (c == '(' || c == '[' || c == '{') {
            stk[sp] = c;
            scol[sp] = col;
            sp++;
        } else if (c == ')' || c == ']' || c == '}') {
            char want = c == ')' ? '(' : (c == ']' ? '[' : '{');
            if (sp == 0 || stk[sp - 1] != want) {
                printf("ERR %d unexpected %c\n", col, c);
                return;
            }
            sp--;
        }
    }
    if (instr) {
        printf("ERR %d unterminated string\n", strcol);
        return;
    }
    if (sp > 0) {
        printf("ERR %d unclosed %c\n", scol[0], stk[0]);
        return;
    }
    printf("OK\n");
}

static void ensure(size_t need) {
    if (need > cap) {
        size_t nc = cap ? cap : 1024;
        while (nc < need) nc *= 2;
        buf = realloc(buf, nc);
        stk = realloc(stk, nc);
        scol = realloc(scol, nc * sizeof(int));
        cap = nc;
    }
}

int main(void) {
    ensure(16384);
    size_t n = 0;
    int c;
    int any = 0;
    while ((c = getchar()) != EOF) {
        if (c == '\n') {
            process(n);
            n = 0;
            any = 0;
        } else {
            ensure(n + 2);
            buf[n++] = (char)c;
            any = 1;
        }
    }
    if (any) process(n);
    return 0;
}
