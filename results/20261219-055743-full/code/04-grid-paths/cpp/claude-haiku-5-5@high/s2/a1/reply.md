This is a breadth-first search from `S`. When a neighbour is first reached, it gets distance `dist[u]+1` and inherits the path count of `u`. Whenever a neighbour is reached again at exactly one more step, its count is increased by `cnt[u]`, modulo 1 000 000 007. The grid has at most 10^6 cells, so this runs in O(H·W).

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    const long long MOD = 1000000007LL;
    int H, W;
    cin >> H >> W;
    vector<string> g(H);
    for (int i = 0; i < H; ++i) {
        cin >> g[i];
    }

    int N = H * W;
    int s = -1, e = -1;
    for (int i = 0; i < H; ++i) {
        for (int j = 0; j < W; ++j) {
            char c = g[i][j];
            if (c == 'S') s = i * W + j;
            else if (c == 'E') e = i * W + j;
        }
    }

    vector<int> dist(N, -1);
    vector<long long> cnt(N, 0);
    vector<int> q;
    q.reserve(N);

    dist[s] = 0;
    cnt[s] = 1;
    q.push_back(s);

    size_t head = 0;
    const int dr[4] = {-1, 1, 0, 0};
    const int dc[4] = {0, 0, -1, 1};

    while (head < q.size()) {
        int u = q[head++];
        int r = u / W, c = u % W;
        for (int d = 0; d < 4; ++d) {
            int nr = r + dr[d], nc = c + dc[d];
            if (nr < 0 || nr >= H || nc < 0 || nc >= W) continue;
            if (g[nr][nc] == '#') continue;
            int v = nr * W + nc;
            if (dist[v] == -1) {
                dist[v] = dist[u] + 1;
                cnt[v] = cnt[u];
                q.push_back(v);
            } else if (dist[v] == dist[u] + 1) {
                cnt[v] = (cnt[v] + cnt[u]) % MOD;
            }
        }
    }

    if (e < 0 || dist[e] == -1) {
        cout << "-1 0\n";
    } else {
        cout << dist[e] << " " << cnt[e] % MOD << "\n";
    }
    return 0;
}
```