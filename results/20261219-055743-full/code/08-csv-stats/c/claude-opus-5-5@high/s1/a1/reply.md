The program reads the whole input into memory and parses it in one pass. It keeps running statistics for each column, so no rows are stored.

**Parsing**
- A field that starts with `"` is read up to its closing quote. Inside it, `""` becomes a single `"`, and commas and newlines are kept as part of the value.
- Any other field runs until the next `,`, `\n`, or end of input.
- After each field, a `,` means another field follows. A `\n` or end of input ends the record.
- If a `\n` is the last byte of the input, no new record starts after it.

**Statistics per column**
- **Header:** the first record's fields are saved as the column headers.
- **Non-empty count:** incremented for every value with length greater than zero.
- **Integer check:** the column stays "integer" only while every non-empty value matches an optional `-` followed by one or more digits.
- **Min / max / sum:** integer values are parsed into 64-bit numbers as they are read. Leading zeros are harmless, and `-0` becomes `0`.
- **Longest value:** the length in bytes of the longest unquoted value.

**Output**
- `empty` if the column has no non-empty values.
- Otherwise `int` if every non-empty value was an integer.
- Otherwise `text`.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *buf;
static size_t len, pos;

typedef struct {
    char *header;
    long long cnt;
    int allint;
    long long mn, mx, sum;
    size_t maxlen;
} Col;

static Col *cols;
static size_t ncols, capcols;
static char *val;

/* parse a field into val, return its length */
static size_t parse_field(void) {
    size_t vl = 0;
    if (pos < len && buf[pos] == '"') {
        pos++;
        while (pos < len) {
            if (buf[pos] == '"') {
                if (pos + 1 < len && buf[pos + 1] == '"') {
                    val[vl++] = '"';
                    pos += 2;
                } else {
                    pos++;
                    break;
                }
            } else {
                val[vl++] = buf[pos++];
            }
        }
        /* skip anything until delimiter (shouldn't happen) */
        while (pos < len && buf[pos] != ',' && buf[pos] != '\n') val[vl++] = buf[pos++];
    } else {
        while (pos < len && buf[pos] != ',' && buf[pos] != '\n') val[vl++] = buf[pos++];
    }
    val[vl] = 0;
    return vl;
}

static int is_int(const char *s, size_t n) {
    size_t i = 0;
    if (i < n && s[i] == '-') i++;
    if (i >= n) return 0;
    for (; i < n; i++) if (s[i] < '0' || s[i] > '9') return 0;
    return 1;
}

static long long to_ll(const char *s, size_t n) {
    size_t i = 0;
    int neg = 0;
    if (s[0] == '-') { neg = 1; i = 1; }
    long long v = 0;
    for (; i < n; i++) v = v * 10 + (s[i] - '0');
    return neg ? -v : v;
}

int main(void) {
    size_t cap = 1 << 20;
    buf = malloc(cap);
    len = 0;
    size_t r;
    while ((r = fread(buf + len, 1, cap - len, stdin)) > 0) {
        len += r;
        if (len == cap) { cap *= 2; buf = realloc(buf, cap); }
    }
    val = malloc(len + 2);
    pos = 0;
    if (len == 0) return 0;

    /* header */
    for (;;) {
        size_t vl = parse_field();
        if (ncols == capcols) {
            capcols = capcols ? capcols * 2 : 16;
            cols = realloc(cols, capcols * sizeof(Col));
        }
        Col *c = &cols[ncols++];
        c->header = malloc(vl + 1);
        memcpy(c->header, val, vl + 1);
        c->cnt = 0; c->allint = 1; c->mn = 0; c->mx = 0; c->sum = 0; c->maxlen = 0;
        if (pos < len && buf[pos] == ',') { pos++; continue; }
        if (pos < len) pos++; /* newline */
        break;
    }

    while (pos < len) {
        size_t ci = 0;
        for (;;) {
            size_t vl = parse_field();
            if (ci < ncols) {
                Col *c = &cols[ci];
                if (vl > c->maxlen) c->maxlen = vl;
                if (vl > 0) {
                    c->cnt++;
                    if (c->allint) {
                        if (is_int(val, vl)) {
                            long long v = to_ll(val, vl);
                            if (c->cnt == 1) { c->mn = c->mx = v; }
                            else {
                                if (v < c->mn) c->mn = v;
                                if (v > c->mx) c->mx = v;
                            }
                            c->sum += v;
                        } else c->allint = 0;
                    }
                }
            }
            ci++;
            if (pos < len && buf[pos] == ',') { pos++; continue; }
            if (pos < len) pos++;
            break;
        }
    }

    for (size_t i = 0; i < ncols; i++) {
        Col *c = &cols[i];
        if (c->cnt == 0) printf("%s: empty\n", c->header);
        else if (c->allint)
            printf("%s: int count=%lld min=%lld max=%lld sum=%lld\n", c->header, c->cnt, c->mn, c->mx, c->sum);
        else
            printf("%s: text count=%lld maxlen=%zu\n", c->header, c->cnt, c->maxlen);
    }
    return 0;
}
```