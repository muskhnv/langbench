#include <stdint.h>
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
    char *header;
    size_t count;  /* non-empty values */
    int all_int;   /* every non-empty value so far is an integer */
    int64_t min, max, sum;
    size_t maxlen;
} Column;

static Column *cols;
static size_t ncols, cap_cols;

/* ^-?[0-9]+$ ; on success stores the value (|v| <= 1e12, leading zeros allowed) */
static int parse_int(const char *v, size_t len, int64_t *out) {
    size_t i = 0;
    int neg = 0;
    if (i < len && v[i] == '-') {
        neg = 1;
        i++;
    }
    if (i == len) return 0;
    int64_t x = 0;
    for (; i < len; i++) {
        if (v[i] < '0' || v[i] > '9') return 0;
        x = x * 10 + (v[i] - '0');
    }
    *out = neg ? -x : x;
    return 1;
}

static void add_value(size_t c, const char *v, size_t len) {
    if (c >= ncols || len == 0) return;
    Column *col = &cols[c];
    col->count++;
    if (len > col->maxlen) col->maxlen = len;
    if (!col->all_int) return;
    int64_t x;
    if (!parse_int(v, len, &x)) {
        col->all_int = 0;
        return;
    }
    if (col->count == 1 || x < col->min) col->min = x;
    if (col->count == 1 || x > col->max) col->max = x;
    col->sum += x;
}

int main(void) {
    size_t n;
    char *data = read_all(&n);

    char *val = malloc(n + 1); /* unquoted value scratch buffer */
    size_t rec = 0;            /* record index; 0 = header */
    size_t field = 0;          /* field index within the record */
    size_t i = 0;

    cap_cols = 16;
    cols = calloc(cap_cols, sizeof *cols);

    while (i < n) {
        /* parse one field into val[0..vlen) */
        size_t vlen = 0;
        if (data[i] == '"') {
            i++;
            while (i < n) {
                if (data[i] == '"') {
                    if (i + 1 < n && data[i + 1] == '"') {
                        val[vlen++] = '"';
                        i += 2;
                    } else {
                        i++;
                        break;
                    }
                } else {
                    val[vlen++] = data[i++];
                }
            }
        } else {
            while (i < n && data[i] != ',' && data[i] != '\n') val[vlen++] = data[i++];
        }

        if (rec == 0) {
            if (ncols == cap_cols) {
                cap_cols *= 2;
                cols = realloc(cols, cap_cols * sizeof *cols);
            }
            Column *col = &cols[ncols++];
            memset(col, 0, sizeof *col);
            col->header = malloc(vlen + 1);
            memcpy(col->header, val, vlen);
            col->header[vlen] = '\0';
            col->all_int = 1;
        } else {
            add_value(field, val, vlen);
        }
        field++;

        if (i >= n) break;
        if (data[i] == ',') {
            i++;
            if (i == n) { /* trailing comma at EOF: one more empty field */
                if (rec == 0) {
                    if (ncols == cap_cols) {
                        cap_cols *= 2;
                        cols = realloc(cols, cap_cols * sizeof *cols);
                    }
                    Column *col = &cols[ncols++];
                    memset(col, 0, sizeof *col);
                    col->header = calloc(1, 1);
                    col->all_int = 1;
                }
            }
            continue;
        }
        /* newline: end of record */
        rec++;
        field = 0;
        i++;
    }

    for (size_t c = 0; c < ncols; c++) {
        Column *col = &cols[c];
        if (col->count == 0)
            printf("%s: empty\n", col->header);
        else if (col->all_int)
            printf("%s: int count=%zu min=%lld max=%lld sum=%lld\n", col->header, col->count,
                   (long long)col->min, (long long)col->max, (long long)col->sum);
        else
            printf("%s: text count=%zu maxlen=%zu\n", col->header, col->count, col->maxlen);
    }
    return 0;
}
