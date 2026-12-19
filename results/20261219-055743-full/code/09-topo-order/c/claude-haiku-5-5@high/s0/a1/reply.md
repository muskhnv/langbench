This uses Kahn's algorithm with a min-heap. Tasks with zero remaining in-degree go into the heap, and the smallest available task is always taken next, which gives the lexicographically smallest order. If fewer than `n` tasks get output, there is a cycle (self-loops included, since they keep a task's in-degree above zero). Edges are stored as a linked-list adjacency structure and input is read with a buffered reader to handle the size limits.

```c
#include <stdio.h>
#include <stdlib.h>

static int *heap;
static int hsz = 0;

static void hpush(int v) {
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

static int readInt(int *out) {
    int c = getchar();
    while (c != EOF && (c < '0' || c > '9') && c != '-') c = getchar();
    if (c == EOF) return 0;
    int neg = 0;
    if (c == '-') { neg = 1; c = getchar(); }
    int x = 0;
    while (c >= '0' && c <= '9') {
        x = x * 10 + (c - '0');
        c = getchar();
    }
    *out = neg ? -x : x;
    return 1;
}

int main(void) {
    int n, m;
    if (!readInt(&n)) return 0;
    readInt(&m);

    int *head = malloc(sizeof(int) * (n + 1));
    int *nxt = malloc(sizeof(int) * (m + 1));
    int *to = malloc(sizeof(int) * (m + 1));
    int *indeg = calloc(n + 1, sizeof(int));
    heap = malloc(sizeof(int) * (n + 1));
    int *res = malloc(sizeof(int) * (n + 1));

    for (int i = 0; i <= n; i++) head[i] = -1;

    for (int i = 0; i < m; i++) {
        int a, b;
        readInt(&a);
        readInt(&b);
        to[i] = b;
        nxt[i] = head[a];
        head[a] = i;
        indeg[b]++;
    }

    for (int v = 1; v <= n; v++)
        if (indeg[v] == 0) hpush(v);

    int cnt = 0;
    while (hsz > 0) {
        int u = hpop();
        res[cnt++] = u;
        for (int e = head[u]; e != -1; e = nxt[e]) {
            int v = to[e];
            if (--indeg[v] == 0) hpush(v);
        }
    }

    if (cnt < n) {
        printf("CYCLE\n");
    } else {
        char *buf = malloc((size_t)n * 8 + 16);
        size_t pos = 0;
        for (int i = 0; i < n; i++) {
            if (i) buf[pos++] = ' ';
            char tmp[12];
            int len = 0;
            int x = res[i];
            do {
                tmp[len++] = (char)('0' + x % 10);
                x /= 10;
            } while (x > 0);
            while (len > 0) buf[pos++] = tmp[--len];
        }
        buf[pos++] = '\n';
        fwrite(buf, 1, pos, stdout);
        free(buf);
    }

    free(head); free(nxt); free(to); free(indeg); free(heap); free(res);
    return 0;
}
```