The program reads input one line at a time and scans each line from left to right, applying the rules in the order given.

- **Bracket stack.** Each open bracket is pushed together with its column.
  - When a closing bracket arrives, it is checked against the top of the stack.
  - A mismatch, or a closing bracket with nothing open, prints `unexpected` and stops scanning that line.
  - If brackets are still open at the end, the report uses `stack[0]`, which is the leftmost one still open.
- **Strings.** A `"` outside a string starts one, and the program remembers its column.
  - Inside a string, a backslash skips the next character.
  - A backslash at the very end of the line escapes nothing.
  - If the line ends while still inside a string, it reports `unterminated string`. This check comes before the unclosed-bracket check, as rule 2 precedes rule 3.
- **Line reading.**
  - Lines are read with `getchar` into a buffer that grows as needed.
  - A trailing `\r` is removed. It is not printable ASCII, so it cannot be part of real content.
  - A last line with no final `\n` is still processed, as a safety measure.

```c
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
```