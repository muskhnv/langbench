This is a breadth-first search from `S` that also counts paths. Each cell's count is the sum of the counts of its neighbours one step closer to `S`, taken modulo 1 000 000 007. BFS processes cells in distance order, so when `E` is reached its count is final. The program reads the grid with `scanf("%s")`, which is safe because rows contain no spaces.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MOD 1000000007ULL

int main(void) {
    int H, W;
    if (scanf("%d %d", &H, &W) != 2) return 0;
    size_t N = (size_t)H * (size_t)W;
    char *grid = malloc(N + 1);
    char *line = malloc((size_t)W + 16);
    for (int i = 0; i < H; i++) {
        scanf("%s", line);
        memcpy(grid + (size_t)i * W, line, W);
    }
    free(line);

    int *dist = malloc(N * sizeof(int));
    unsigned int *cnt = malloc(N * sizeof(unsigned int));
    int *queue = malloc(N * sizeof(int));
    long long s = -1, e = -1;
    for (size_t i = 0; i < N; i++) {
        dist[i] = -1;
        cnt[i] = 0;
        if (grid[i] == 'S') s = (long long)i;
        else if (grid[i] == 'E') e = (long long)i;
    }
    if (s < 0 || e < 0) {
        printf("-1 0\n");
        return 0;
    }

    size_t head = 0, tail = 0;
    dist[s] = 0;
    cnt[s] = 1;
    queue[tail++] = (int)s;

    while (head < tail) {
        int u = queue[head++];
        int r = u / W, c = u % W;
        int du = dist[u];
        unsigned long long cu = cnt[u];
        /* four neighbours */
        for (int k = 0; k < 4; k++) {
            int nr = r, nc = c;
            if (k == 0) nr = r - 1;
            else if (k == 1) nr = r + 1;
            else if (k == 2) nc = c - 1;
            else nc = c + 1;
            if (nr < 0 || nr >= H || nc < 0 || nc >= W) continue;
            int v = nr * W + nc;
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = (unsigned int)cu;
                queue[tail++] = v;
            } else if (dist[v] == du + 1) {
                cnt[v] = (unsigned int)(((unsigned long long)cnt[v] + cu) % MOD);
            }
        }
    }

    if (dist[e] == -1) {
        printf("-1 0\n");
    } else {
        printf("%d %u\n", dist[e], cnt[e]);
    }
    free(grid);
    free(dist);
    free(cnt);
    free(queue);
    return 0;
}
```