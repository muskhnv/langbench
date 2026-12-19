#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MOD 1000000007u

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

int main(void) {
    size_t n;
    char *buf = read_all(&n);
    char *q = buf;
    long h = strtol(q, &q, 10);
    long w = strtol(q, &q, 10);
    char *nl = memchr(buf, '\n', n);
    size_t pos = nl ? (size_t)(nl - buf) + 1 : n;

    size_t cells = (size_t)h * (size_t)w;
    char *grid = malloc(cells);
    memset(grid, '#', cells);
    for (long r = 0; r < h && pos < n; r++) {
        char *e = memchr(buf + pos, '\n', n - pos);
        size_t end = e ? (size_t)(e - buf) : n;
        size_t rowlen = end - pos;
        if (rowlen > (size_t)w) rowlen = (size_t)w;
        memcpy(grid + (size_t)r * (size_t)w, buf + pos, rowlen);
        pos = end + 1;
    }

    long start = -1, goal = -1;
    for (size_t i = 0; i < cells; i++) {
        if (grid[i] == 'S') start = (long)i;
        else if (grid[i] == 'E') goal = (long)i;
    }

    int32_t *dist = malloc(cells * sizeof *dist);
    uint32_t *ways = calloc(cells, sizeof *ways);
    int32_t *queue = malloc(cells * sizeof *queue);
    for (size_t i = 0; i < cells; i++) dist[i] = -1;

    size_t head = 0, tail = 0;
    dist[start] = 0;
    ways[start] = 1;
    queue[tail++] = (int32_t)start;
    while (head < tail) {
        int32_t v = queue[head++];
        long r = v / w, c = v % w;
        long nbr[4];
        int k = 0;
        if (r > 0) nbr[k++] = v - w;
        if (r + 1 < h) nbr[k++] = v + w;
        if (c > 0) nbr[k++] = v - 1;
        if (c + 1 < w) nbr[k++] = v + 1;
        for (int i = 0; i < k; i++) {
            long u = nbr[i];
            if (grid[u] == '#') continue;
            if (dist[u] == -1) {
                dist[u] = dist[v] + 1;
                ways[u] = ways[v];
                queue[tail++] = (int32_t)u;
            } else if (dist[u] == dist[v] + 1) {
                ways[u] = (ways[u] + ways[v]) % MOD;
            }
        }
    }

    if (dist[goal] == -1) puts("-1 0");
    else printf("%d %u\n", dist[goal], ways[goal]);
    return 0;
}
