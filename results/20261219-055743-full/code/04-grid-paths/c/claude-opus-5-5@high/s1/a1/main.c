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
