Run a BFS from `S` that computes each cell's distance and, at the same time, the number of shortest paths reaching it.

**Counting rule.** When a cell `u` is popped, look at each free neighbour `v`:
- If `v` is unvisited, set `dist[v] = dist[u] + 1`, set `cnt[v] = cnt[u]`, and push `v`.
- If `v` was already visited and `dist[v] == dist[u] + 1`, add `cnt[u]` to `cnt[v]` modulo 1 000 000 007.

**Why the counts are final when used.** BFS pops cells in nondecreasing distance order. So every cell at distance `d` is popped before any cell at distance `d+1`. By the time a cell at distance `d+1` is popped, all of its predecessors at distance `d` have already added their counts to it.

**Output.**
- If `E` is reached, print `dist[E]` and `cnt[E]`.
- If `E` is never visited, print `-1 0`.

**Implementation details.**
- The grid has up to 10^6 cells. `dist` is an int array of that size, `cnt` an int array, and the queue an int array of size `H·W`.
- Read each grid row with `scanf("%s")`. A row of `W` characters has no spaces, so this reads it whole.

**Check on the example.** The shortest length is 5, and there are 3 paths:
- right, right, down, right, down
- down, down, right, right, right
- right, right, down, down, right

This matches the expected output `5 3`.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MOD 1000000007

int main(void) {
    int H, W;
    if (scanf("%d %d", &H, &W) != 2) return 0;
    int N = H * W;
    char *g = malloc((size_t)N + 1);
    char *row = malloc((size_t)W + 2);
    int s = -1, e = -1;
    for (int i = 0; i < H; i++) {
        if (scanf("%s", row) != 1) row[0] = 0;
        for (int j = 0; j < W; j++) {
            char c = row[j];
            g[i * W + j] = c;
            if (c == 'S') s = i * W + j;
            else if (c == 'E') e = i * W + j;
        }
    }
    int *dist = malloc(sizeof(int) * N);
    int *cnt = malloc(sizeof(int) * N);
    int *q = malloc(sizeof(int) * N);
    for (int i = 0; i < N; i++) { dist[i] = -1; cnt[i] = 0; }
    if (s < 0 || e < 0) { printf("-1 0\n"); return 0; }
    int qh = 0, qt = 0;
    dist[s] = 0; cnt[s] = 1; q[qt++] = s;
    while (qh < qt) {
        int u = q[qh++];
        int r = u / W, c = u % W;
        int nb[4]; int k = 0;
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
                q[qt++] = v;
            } else if (dist[v] == dist[u] + 1) {
                cnt[v] += cnt[u];
                if (cnt[v] >= MOD) cnt[v] -= MOD;
            }
        }
    }
    if (dist[e] == -1) printf("-1 0\n");
    else printf("%d %d\n", dist[e], cnt[e]);
    return 0;
}
```