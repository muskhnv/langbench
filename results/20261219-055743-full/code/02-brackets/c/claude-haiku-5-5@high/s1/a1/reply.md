```c
#include <stdio.h>
#include <stdlib.h>

/* Read one line (without the trailing '\n') into a dynamically grown buffer.
   Returns the length, or -1 at EOF when nothing was read. */
static long read_line(char **buf, size_t *cap) {
    size_t len = 0;
    int c;
    int got_any = 0;
    while ((c = getc(stdin)) != EOF) {
        got_any = 1;
        if (c == '\n') break;
        if (len + 1 >= *cap) {
            size_t nc = *cap ? *cap * 2 : 256;
            char *nb = realloc(*buf, nc);
            if (!nb) { fprintf(stderr, "out of memory\n"); exit(1); }
            *buf = nb;
            *cap = nc;
        }
        (*buf)[len++] = (char)c;
    }
    if (!got_any) return -1;
    if (*cap == 0) {
        char *nb = malloc(1);
        if (!nb) { exit(1); }
        *buf = nb;
        *cap = 1;
    }
    (*buf)[len] = '\0';
    return (long)len;
}

int main(void) {
    char *buf = NULL;
    size_t cap = 0;
    long lenl;

    while ((lenl = read_line(&buf, &cap)) >= 0) {
        size_t len = (size_t)lenl;
        /* strip a stray carriage return, if any */
        if (len > 0 && buf[len - 1] == '\r') {
            len--;
            buf[len] = '\0';
        }

        char *sc = malloc(len + 1);
        size_t *scol = malloc((len + 1) * sizeof(size_t));
        if (!sc || !scol) { fprintf(stderr, "out of memory\n"); return 1; }
        size_t top = 0;

        int in_str = 0;
        size_t str_col = 0;
        int errored = 0;

        for (size_t i = 0; i < len && !errored; i++) {
            char c = buf[i];
            size_t col = i + 1;
            if (in_str) {
                if (c == '\\') {
                    if (i + 1 < len) i++;  /* escape skips next char */
                    /* else: backslash at end of line escapes nothing */
                } else if (c == '"') {
                    in_str = 0;
                }
                continue;
            }
            if (c == '"') {
                in_str = 1;
                str_col = col;
            } else if (c == '(' || c == '[' || c == '{') {
                sc[top] = c;
                scol[top] = col;
                top++;
            } else if (c == ')' || c == ']' || c == '}') {
                char want = (c == ')') ? '(' : (c == ']') ? '[' : '{';
                if (top == 0 || sc[top - 1] != want) {
                    printf("ERR %zu unexpected %c\n", col, c);
                    errored = 1;
                } else {
                    top--;
                }
            }
        }

        if (!errored) {
            if (in_str) {
                printf("ERR %zu unterminated string\n", str_col);
            } else if (top > 0) {
                printf("ERR %zu unclosed %c\n", scol[0], sc[0]);
            } else {
                printf("OK\n");
            }
        }

        free(sc);
        free(scol);
    }

    free(buf);
    return 0;
}
```