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

static char *cur;

static long read_long(void) {
    while (*cur && (*cur < '0' || *cur > '9')) cur++;
    long v = 0;
    while (*cur >= '0' && *cur <= '9') v = v * 10 + (*cur++ - '0');
    return v;
}

/* binary min-heap of task numbers */
static int32_t *heap;
static size_t heap_n;

static void heap_push(int32_t x) {
    size_t i = heap_n++;
    while (i > 0) {
        size_t p = (i - 1) / 2;
        if (heap[p] <= x) break;
        heap[i] = heap[p];
        i = p;
    }
    heap[i] = x;
}

static int32_t heap_pop(void) {
    int32_t top = heap[0];
    int32_t x = heap[--heap_n];
    size_t i = 0;
    for (;;) {
        size_t c = 2 * i + 1;
        if (c >= heap_n) break;
        if (c + 1 < heap_n && heap[c + 1] < heap[c]) c++;
        if (heap[c] >= x) break;
        heap[i] = heap[c];
        i = c;
    }
    if (heap_n > 0) heap[i] = x;
    return top;
}

int main(void) {
    size_t len;
    cur = read_all(&len);
    long n = read_long(), m = read_long();

    int32_t *ea = malloc((size_t)(m > 0 ? m : 1) * sizeof *ea);
    int32_t *eb = malloc((size_t)(m > 0 ? m : 1) * sizeof *eb);
    int32_t *start = calloc((size_t)n + 2, sizeof *start); /* CSR offsets */
    int32_t *indeg = calloc((size_t)n + 1, sizeof *indeg);
    for (long i = 0; i < m; i++) {
        ea[i] = (int32_t)read_long();
        eb[i] = (int32_t)read_long();
        start[ea[i] + 1]++;
        indeg[eb[i]]++;
    }
    for (long v = 1; v <= n; v++) start[v + 1] += start[v];
    int32_t *adj = malloc((size_t)(m > 0 ? m : 1) * sizeof *adj);
    int32_t *fill = malloc(((size_t)n + 1) * sizeof *fill);
    memcpy(fill, start, ((size_t)n + 1) * sizeof *fill);
    for (long i = 0; i < m; i++) adj[fill[ea[i]]++] = eb[i];

    heap = malloc(((size_t)n + 1) * sizeof *heap);
    for (long v = 1; v <= n; v++)
        if (indeg[v] == 0) heap_push((int32_t)v);

    int32_t *order = malloc(((size_t)n + 1) * sizeof *order);
    long cnt = 0;
    while (heap_n > 0) {
        int32_t v = heap_pop();
        order[cnt++] = v;
        for (int32_t e = start[v]; e < start[v + 1]; e++)
            if (--indeg[adj[e]] == 0) heap_push(adj[e]);
    }

    if (cnt < n) {
        puts("CYCLE");
        return 0;
    }
    static char outbuf[1 << 16];
    setvbuf(stdout, outbuf, _IOFBF, sizeof outbuf);
    for (long i = 0; i < n; i++) printf(i ? " %d" : "%d", order[i]);
    putchar('\n');
    return 0;
}
