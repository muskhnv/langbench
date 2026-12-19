#include <cstdio>
#include <iostream>
#include <string>
#include <vector>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int H, W;
    if (!(std::cin >> H >> W)) return 0;
    std::vector<std::string> g(H);
    for (int r = 0; r < H; ++r) std::cin >> g[r];
    const long long MOD = 1000000007LL;
    int N = H * W, S = -1, E = -1;
    for (int r = 0; r < H; ++r)
        for (int c = 0; c < W; ++c) {
            if (g[r][c] == 'S') S = r * W + c;
            if (g[r][c] == 'E') E = r * W + c;
        }
    std::vector<int> dist(N, -1), q(N);
    std::vector<long long> ways(N, 0);
    int qh = 0, qt = 0;
    dist[S] = 0;
    ways[S] = 1;
    q[qt++] = S;
    const int dr[4] = {-1, 1, 0, 0}, dc[4] = {0, 0, -1, 1};
    while (qh < qt) {
        int u = q[qh++];
        if (u == E) break;  // all predecessors of E already processed
        int r = u / W, c = u % W;
        for (int d = 0; d < 4; ++d) {
            int nr = r + dr[d], nc = c + dc[d];
            if (nr < 0 || nr >= H || nc < 0 || nc >= W) continue;
            if (g[nr][nc] == '#') continue;
            int v = nr * W + nc;
            if (dist[v] == -1) {
                dist[v] = dist[u] + 1;
                ways[v] = ways[u];
                q[qt++] = v;
            } else if (dist[v] == dist[u] + 1) {
                ways[v] = (ways[v] + ways[u]) % MOD;
            }
        }
    }
    if (dist[E] == -1) std::printf("-1 0\n");
    else std::printf("%d %lld\n", dist[E], ways[E] % MOD);
}
