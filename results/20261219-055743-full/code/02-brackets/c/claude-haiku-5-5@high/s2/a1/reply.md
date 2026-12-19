```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Reads one line (without the trailing '\n') into *buf.
   Returns the length, or -1 if EOF was reached with nothing read. */
static long read_line(FILE *f, char **buf, size_t *cap) {
    size_t len = 0;
    int c;
    int got_any = 0;
    while ((c = getc(f)) != EOF) {
        got_any = 1;
        if (c == '\n') break;
        if (len + 1 >= *cap) {
            size_t nc = *cap ? *cap * 2 : 256;
            char *nb = realloc(*buf, nc);
            if (!nb) {
                fprintf(stderr, "out of memory\n");
                exit(1);
            }
            *buf = nb;
            *cap = nc;
        }
        (*buf)[len++] = (char)c;
    }
    if (!got_any) return -1;
    if (*cap == 0) {
        char *nb = malloc(1);
        if (!nb) exit(1);
        *buf = nb;
        *cap = 1;
    }
    (*buf)[len] = '\0';
    return (long)len;
}

static char match_of(char c) {
    if (c == ')') return '(';
    if (c == ']') return '[';
    if (c == '}') return '{';
    return 0;
}

static void process(const char *s, size_t len, char *st, size_t *pos) {
    size_t top = 0;
    size_t i;
    for (i = 0; i < len; i++) {
        char c = s[i];
        if (c == '"') {
            size_t start = i;
            size_t j = i + 1;
            int terminated = 0;
            while (j < len) {
                if (s[j] == '\\') {
                    j += 2;
                    continue;
                }
                if (s[j] == '"') {
                    terminated = 1;
                    break;
                }
                j++;
            }
            if (!terminated) {
                printf("ERR %zu unterminated string\n", start + 1);
                return;
            }
            i = j;
        } else if (c == '(' || c == '[' || c == '{') {
            st[top] = c;
            pos[top] = i;
            top++;
        } else if (c == ')' || c == ']' || c == '}') {
            if (top == 0 || st[top - 1] != match_of(c)) {
                printf("ERR %zu unexpected %c\n", i + 1, c);
                return;
            }
            top--;
        }
    }
    if (top > 0) {
        printf("ERR %zu unclosed %c\n", pos[0] + 1, st[0]);
    } else {
        printf("OK\n");
    }
}

int main(void) {
    char *buf = NULL;
    size_t cap = 0;
    char *st = NULL;
    size_t *pos = NULL;
    size_t stcap = 0;

    while (1) {
        long len = read_line(stdin, &buf, &cap);
        if (len < 0) break;
        if ((size_t)len + 1 > stcap) {
            size_t nc = (size_t)len + 1;
            char *ns = realloc(st, nc);
            size_t *np = realloc(pos, nc * sizeof(size_t));
            if (!ns || !np) {
                fprintf(stderr, "out of memory\n");
                return 1;
            }
            st = ns;
            pos = np;
            stcap = nc;
        }
        process(buf, (size_t)len, st, pos);
    }

    free(buf);
    free(st);
    free(pos);
    return 0;
}
```