```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Process one line [s, s+len). sc/scol are scratch stacks with capacity >= len. */
static void process(const char *s, size_t len, char *sc, int *scol) {
    size_t top = 0;
    int inStr = 0;
    int strStart = 0;

    for (size_t i = 0; i < len; i++) {
        int col = (int)i + 1;
        char c = s[i];

        if (inStr) {
            if (c == '\\') {
                if (i + 1 < len) i++;   /* escape next char */
            } else if (c == '"') {
                inStr = 0;
            }
            continue;
        }

        if (c == '"') {
            inStr = 1;
            strStart = col;
            continue;
        }

        if (c == '(' || c == '[' || c == '{') {
            sc[top] = c;
            scol[top] = col;
            top++;
        } else if (c == ')' || c == ']' || c == '}') {
            char want = (c == ')') ? '(' : (c == ']') ? '[' : '{';
            if (top == 0 || sc[top - 1] != want) {
                printf("ERR %d unexpected %c\n", col, c);
                return;
            }
            top--;
        }
    }

    if (inStr) {
        printf("ERR %d unterminated string\n", strStart);
    } else if (top > 0) {
        printf("ERR %d unclosed %c\n", scol[0], sc[0]);
    } else {
        puts("OK");
    }
}

int main(void) {
    size_t cap = 1 << 16, n = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;

    int c;
    while ((c = getchar()) != EOF) {
        if (n + 1 >= cap) {
            cap *= 2;
            char *nb = realloc(buf, cap);
            if (!nb) { free(buf); return 1; }
            buf = nb;
        }
        buf[n++] = (char)c;
    }

    char *sc = malloc(n + 1);
    int *scol = malloc(sizeof(int) * (n + 1));
    if (!sc || !scol) return 1;

    size_t p = 0;
    while (p < n) {
        size_t e = p;
        while (e < n && buf[e] != '\n') e++;
        process(buf + p, e - p, sc, scol);
        p = e + 1;
    }

    free(sc);
    free(scol);
    free(buf);
    return 0;
}
```