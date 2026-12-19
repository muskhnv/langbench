#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MOD 1000000007LL

int main(void) {
    int H, W;
    if (scanf("%d %d", &H, &W) != 2) return 0;
    int N = H * W;
    char *g = malloc((size_t)N + 1);
    char *buf = malloc((size_t)W + 16 > 4096 ? (size_t)W + 16 : 4096);
    int s = -1, e = -1;
    for (int i = 0; i < H; i++) {
        if (scanf("%s", buf) != 1) buf[0] = 0;
        int len = (int)strlen(buf);
        for (int j = 0; j < W; j++) {
            char c = j < len ? buf[j] : '#';
            g[i * W + j] = c;
            if (c == 'S') s = i * W + j;
            if (c == 'E') e = i * W + j;
        }
    }
    if (s < 0 || e < 0) { printf("-1 0\n"); return 0; }
    int *dist = malloc(sizeof(int) * (size_t)N);
    long long *cnt = calloc((size_t)N, sizeof(long long));
    int *q = malloc(sizeof(int) * (size_t)N);
    for (int i = 0; i < N; i++) dist[i] = -1;
    int head = 0, tail = 0;
    dist[s] = 0; cnt[s] = 1; q[tail++] = s;
    int dr[4] = {-1, 1, 0, 0}, dc[4] = {0, 0, -1, 1};
    while (head < tail) {
        int u = q[head++];
        int r = u / W, c = u % W;
        for (int k = 0; k < 4; k++) {
            int nr = r + dr[k], nc = c + dc[k];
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
    if (dist[e] < 0) printf("-1 0\n");
    else printf("%d %lld\n", dist[e], cnt[e] % MOD);
    return 0;
}
