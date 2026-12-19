This is a BFS from `S` that also counts shortest paths. When a cell is first reached, it takes the count of the cell it was reached from. When a neighbour is found at distance exactly one more than the current cell, its count is added in. Every cell at distance `d` is popped before any cell at distance `d+1`, so each count is final by the time it is used. The answer is the distance and count at `E`, or `-1 0` if `E` is not reached. The grid has at most 10^6 cells, so this runs in O(H·W).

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

    int dr[4] = {-1, 1, 0, 0};
    int dc[4] = {0, 0, -1, 1};

    size_t head = 0;
    while (head < q.size()) {
        int u = q[head++];
        int ur = u / W, uc = u % W;
        for (int k = 0; k < 4; ++k) {
            int nr = ur + dr[k];
            int nc = uc + dc[k];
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