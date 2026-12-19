The program reads each line, scans it left to right, and prints a result as soon as the line ends.

**Strings.** A `"` opens a string. The column of the opening quote is remembered. Inside a string:
- A backslash skips the next character, if there is one.
- An unescaped `"` closes the string.
- If the line ends while still inside a string, the result is `ERR <col> unterminated string`, using the opening quote's column.

**Brackets.** Outside strings, each opening bracket is pushed onto a stack together with its column.
- A closing bracket must match the bracket on top of the stack. If the stack is empty or the top does not match, the result is `ERR <col> unexpected <char>` and scanning of that line stops.
- If brackets are still open at the end of the line, the leftmost one is at the bottom of the stack (index 0). It is reported as `ERR <col> unclosed <char>`.

**Order of checks.** An unexpected closing bracket is reported first. Otherwise an unterminated string takes priority over unclosed brackets. If neither applies, the line prints `OK`.

**Line reading.** Lines are read character by character into a growing buffer, so length is not a concern. A final line with no trailing `\n` is still processed if it is non-empty.

```c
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
```