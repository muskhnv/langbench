This is a breadth-first search from `S`. Each cell's count is the number of shortest paths reaching it. When a neighbour is first discovered, it inherits the current cell's count. When it is already at the next distance level, the count is added in modulo 1 000 000 007. Every predecessor is popped before a cell itself, so each count is final when it is used.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MOD 1000000007LL

int main(void) {
    int H, W;
    if (scanf("%d %d", &H, &W) != 2) return 0;
    char *g = malloc((size_t)H * W + 1);
    static char buf[2105];
    for (int i = 0; i < H; i++) {
        scanf("%2100s", buf);
        memcpy(g + (size_t)i * W, buf, W);
    }
    int N = H * W;
    int *dist = malloc(sizeof(int) * N);
    long long *cnt = malloc(sizeof(long long) * N);
    int *q = malloc(sizeof(int) * N);
    for (int i = 0; i < N; i++) { dist[i] = -1; cnt[i] = 0; }
    int s = -1, e = -1;
    for (int i = 0; i < N; i++) {
        if (g[i] == 'S') s = i;
        else if (g[i] == 'E') e = i;
    }
    int head = 0, tail = 0;
    dist[s] = 0;
    cnt[s] = 1;
    q[tail++] = s;
    int dr[4] = {-1, 1, 0, 0};
    int dc[4] = {0, 0, -1, 1};
    while (head < tail) {
        int u = q[head++];
        int r = u / W, c = u % W;
        for (int d = 0; d < 4; d++) {
            int nr = r + dr[d], nc = c + dc[d];
            if (nr < 0 || nr >= H || nc < 0 || nc >= W) continue;
            int v = nr * W + nc;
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
    if (e < 0 || dist[e] == -1) {
        printf("-1 0\n");
    } else {
        printf("%d %lld\n", dist[e], cnt[e] % MOD);
    }
    return 0;
}
```