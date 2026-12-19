This is a BFS from `S` over the grid. Each cell's count of shortest paths is the sum of the counts of its predecessors one level closer. BFS pops cells in nondecreasing distance, so when a cell is popped its count is already final. The grid is read with `scanf("%s")`, which is safe because rows contain no spaces.

```c
#include <stdio.h>
#include <stdlib.h>

#define MOD 1000000007LL

int main(void) {
    int H, W;
    if (scanf("%d %d", &H, &W) != 2) return 0;
    int N = H * W;
    char *g = malloc((size_t)N + 1);
    char *line = malloc((size_t)W + 16);
    for (int i = 0; i < H; i++) {
        scanf("%s", line);
        for (int j = 0; j < W; j++) {
            g[i * W + j] = line[j];
        }
    }
    int s = -1, e = -1;
    for (int i = 0; i < N; i++) {
        if (g[i] == 'S') s = i;
        else if (g[i] == 'E') e = i;
    }
    int *dist = malloc(sizeof(int) * (size_t)N);
    long long *cnt = malloc(sizeof(long long) * (size_t)N);
    int *q = malloc(sizeof(int) * (size_t)N);
    for (int i = 0; i < N; i++) {
        dist[i] = -1;
        cnt[i] = 0;
    }
    if (s < 0 || e < 0) {
        printf("-1 0\n");
        return 0;
    }
    int head = 0, tail = 0;
    dist[s] = 0;
    cnt[s] = 1;
    q[tail++] = s;
    while (head < tail) {
        int u = q[head++];
        int r = u / W, c = u % W;
        int nb[4];
        int k = 0;
        if (r > 0) nb[k++] = u - W;
        if (r < H - 1) nb[k++] = u + W;
        if (c > 0) nb[k++] = u - 1;
        if (c < W - 1) nb[k++] = u + 1;
        for (int t = 0; t < k; t++) {
            int v = nb[t];
            if (g[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = dist[u] + 1;
                cnt[v] = cnt[u];
                q[tail++] = v;
            } else if (dist[v] == dist[u] + 1) {
                cnt[v] = (cnt[v] + cnt[u]) % MOD;
            }
        }
    }
    if (dist[e] == -1) {
        printf("-1 0\n");
    } else {
        printf("%d %lld\n", dist[e], cnt[e] % MOD);
    }
    return 0;
}
```