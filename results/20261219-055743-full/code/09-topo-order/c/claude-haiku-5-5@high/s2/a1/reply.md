This uses Kahn's algorithm with a min-heap: start with all tasks that have no unmet dependencies, repeatedly take the smallest available task, and release its successors. If fewer than `n` tasks get placed, a cycle exists (this also covers `a = b` self-loops, since such a task never reaches in-degree zero). Edges are stored in CSR form, so the whole thing runs in O((n + m) log n).

```c
#include <stdio.h>
#include <stdlib.h>

static int *heap;
static int hsz = 0;

static void push(int v) {
    int i = hsz++;
    heap[i] = v;
    while (i > 0) {
        int p = (i - 1) / 2;
        if (heap[p] > heap[i]) {
            int t = heap[p]; heap[p] = heap[i]; heap[i] = t;
            i = p;
        } else break;
    }
}

static int pop(void) {
    int top = heap[0];
    hsz--;
    if (hsz > 0) {
        heap[0] = heap[hsz];
        int i = 0;
        while (1) {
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
    int *start = calloc(n + 2, sizeof(int));
    for (int i = 0; i < m; i++) {
        int a, b;
        if (scanf("%d %d", &a, &b) != 2) { a = 1; b = 1; }
        ea[i] = a;
        eb[i] = b;
        indeg[b]++;
        start[a]++;
    }
    /* prefix sums for CSR */
    int *pos = malloc(sizeof(int) * (n + 2));
    int acc = 0;
    for (int v = 1; v <= n; v++) {
        int c = start[v];
        start[v] = acc;
        pos[v] = acc;
        acc += c;
    }
    start[n + 1] = acc;
    int *adj = malloc(sizeof(int) * (m > 0 ? m : 1));
    for (int i = 0; i < m; i++) {
        adj[pos[ea[i]]++] = eb[i];
    }

    heap = malloc(sizeof(int) * (n + 1));
    for (int v = 1; v <= n; v++)
        if (indeg[v] == 0) push(v);

    int *order = malloc(sizeof(int) * (n + 1));
    int cnt = 0;
    while (hsz > 0) {
        int v = pop();
        order[cnt++] = v;
        for (int k = start[v]; k < start[v + 1]; k++) {
            int u = adj[k];
            if (--indeg[u] == 0) push(u);
        }
    }

    if (cnt < n) {
        printf("CYCLE\n");
    } else {
        char *buf = malloc((size_t)n * 8 + 16);
        size_t len = 0;
        for (int i = 0; i < n; i++) {
            if (i) buf[len++] = ' ';
            char tmp[12];
            int t = 0, x = order[i];
            while (x > 0) { tmp[t++] = (char)('0' + x % 10); x /= 10; }
            while (t > 0) buf[len++] = tmp[--t];
        }
        buf[len++] = '\n';
        fwrite(buf, 1, len, stdout);
        free(buf);
    }
    return 0;
}
```