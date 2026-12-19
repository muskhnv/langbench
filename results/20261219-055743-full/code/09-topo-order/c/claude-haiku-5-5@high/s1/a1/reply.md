This uses Kahn's algorithm with a min-heap. Whenever several tasks have no remaining prerequisites, the smallest-numbered one is emitted next, which gives the lexicographically smallest order. Duplicate edges are handled by counting in-degree with multiplicity. A self-loop `a = b` keeps that task's in-degree above zero, so it is reported as `CYCLE`. Edges are stored in CSR form, and output goes through a single buffer.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int *heap;
static int hsz = 0;

static void hpush(int x) {
    int i = hsz++;
    heap[i] = x;
    while (i > 0) {
        int p = (i - 1) / 2;
        if (heap[p] > heap[i]) {
            int t = heap[p]; heap[p] = heap[i]; heap[i] = t;
            i = p;
        } else break;
    }
}

static int hpop(void) {
    int top = heap[0];
    hsz--;
    if (hsz > 0) {
        heap[0] = heap[hsz];
        int i = 0;
        for (;;) {
            int l = 2 * i + 1, r = l + 1, s = i;
            if (l < hsz && heap[l] < heap[s]) s = l;
            if (r < hsz && heap[r] < heap[s]) s = r;
            if (s == i) break;
            int t = heap[s]; heap[s] = heap[i]; heap[i] = t;
            i = s;
        }
    }
    return top;
}

int main(void) {
    int n, m;
    if (scanf("%d %d", &n, &m) != 2) return 0;
    int *ea = malloc(sizeof(int) * (m > 0 ? m : 1));
    int *eb = malloc(sizeof(int) * (m > 0 ? m : 1));
    int *indeg = calloc(n + 2, sizeof(int));
    int *head = calloc(n + 2, sizeof(int));
    int *adj = malloc(sizeof(int) * (m > 0 ? m : 1));
    for (int i = 0; i < m; i++) {
        int a, b;
        if (scanf("%d %d", &a, &b) != 2) { a = 1; b = 1; }
        ea[i] = a;
        eb[i] = b;
        indeg[b]++;
        head[a + 1]++;
    }
    /* prefix sums: head[u] = start index for u, u in 1..n */
    for (int i = 1; i <= n + 1; i++) head[i] += head[i - 1];
    int *pos = malloc(sizeof(int) * (n + 2));
    memcpy(pos, head, sizeof(int) * (n + 2));
    for (int i = 0; i < m; i++) {
        adj[pos[ea[i]]++] = eb[i];
    }
    heap = malloc(sizeof(int) * (n + 1));
    for (int u = 1; u <= n; u++) {
        if (indeg[u] == 0) hpush(u);
    }
    int *res = malloc(sizeof(int) * (n + 1));
    int cnt = 0;
    while (hsz > 0) {
        int u = hpop();
        res[cnt++] = u;
        for (int e = head[u]; e < head[u + 1]; e++) {
            int v = adj[e];
            if (--indeg[v] == 0) hpush(v);
        }
    }
    if (cnt < n) {
        printf("CYCLE\n");
        return 0;
    }
    char *out = malloc((size_t)n * 8 + 16);
    size_t p = 0;
    for (int i = 0; i < n; i++) {
        char tmp[16];
        int len = sprintf(tmp, "%d", res[i]);
        memcpy(out + p, tmp, len);
        p += len;
        out[p++] = (i + 1 < n) ? ' ' : '\n';
    }
    fwrite(out, 1, p, stdout);
    return 0;
}
```