This is a BFS from `S` over the grid. When a neighbour is first reached, it gets distance `d+1` and inherits the current cell's path count. When a neighbour is already at distance `d+1`, the current cell's count is added to it. Path counts are kept modulo 1 000 000 007. If `E` is never reached, the program prints `-1 0`.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    int H, W;
    cin >> H >> W;
    vector<string> g(H);
    for (int i = 0; i < H; ++i) {
        cin >> g[i];
    }

    const long long MOD = 1000000007LL;
    int N = H * W;
    vector<int> dist(N, -1);
    vector<long long> cnt(N, 0);

    int s = -1, e = -1;
    for (int i = 0; i < H; ++i) {
        for (int j = 0; j < W; ++j) {
            if (g[i][j] == 'S') s = i * W + j;
            else if (g[i][j] == 'E') e = i * W + j;
        }
    }

    if (s < 0 || e < 0) {
        cout << "-1 0\n";
        return 0;
    }

    vector<int> q;
    q.reserve(N);
    dist[s] = 0;
    cnt[s] = 1;
    q.push_back(s);

    size_t head = 0;
    int dr[4] = {-1, 1, 0, 0};
    int dc[4] = {0, 0, -1, 1};

    while (head < q.size()) {
        int u = q[head++];
        int r = u / W, c = u % W;
        for (int k = 0; k < 4; ++k) {
            int nr = r + dr[k], nc = c + dc[k];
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

    if (dist[e] == -1) {
        cout << "-1 0\n";
    } else {
        cout << dist[e] << " " << cnt[e] % MOD << "\n";
    }
    return 0;
}
```