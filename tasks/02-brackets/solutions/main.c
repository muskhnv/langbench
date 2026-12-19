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

typedef struct {
    char ch;
    size_t col;
} Open;

static Open *stack;
static size_t stack_cap;

static void check(const char *line, size_t len) {
    if (len > stack_cap) {
        stack_cap = len;
        stack = realloc(stack, stack_cap * sizeof *stack);
    }
    size_t top = 0;
    int in_str = 0, esc = 0;
    size_t str_col = 0;
    for (size_t i = 0; i < len; i++) {
        char ch = line[i];
        size_t col = i + 1;
        if (in_str) {
            if (esc) esc = 0;
            else if (ch == '\\') esc = 1;
            else if (ch == '"') in_str = 0;
            continue;
        }
        if (ch == '"') {
            in_str = 1;
            str_col = col;
        } else if (ch == '(' || ch == '[' || ch == '{') {
            stack[top++] = (Open){ch, col};
        } else if (ch == ')' || ch == ']' || ch == '}') {
            char want = ch == ')' ? '(' : ch == ']' ? '[' : '{';
            if (top == 0 || stack[top - 1].ch != want) {
                printf("ERR %zu unexpected %c\n", col, ch);
                return;
            }
            top--;
        }
    }
    if (in_str) printf("ERR %zu unterminated string\n", str_col);
    else if (top > 0) printf("ERR %zu unclosed %c\n", stack[0].col, stack[0].ch);
    else puts("OK");
}

int main(void) {
    size_t n;
    char *buf = read_all(&n);
    size_t pos = 0;
    while (pos < n) {
        char *nl = memchr(buf + pos, '\n', n - pos);
        size_t end = nl ? (size_t)(nl - buf) : n;
        check(buf + pos, end - pos);
        pos = end + 1;
    }
    return 0;
}
