This is a lexicographically smallest topological sort, which Kahn's algorithm solves with a min-heap. Repeated edges are fine because each one adds to the in-degree and is later removed the same way. A self-loop `a = a` keeps that task's in-degree above zero forever, so it is detected as a cycle. If fewer than `n` tasks get output, the program prints `CYCLE`.

```cpp
#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    int n, m;
    cin >> n >> m;
    vector<vector<int>> adj(n + 1);
    vector<int> indeg(n + 1, 0);
    for (int i = 0; i < m; ++i) {
        int a, b;
        cin >> a >> b;
        adj[a].push_back(b);
        indeg[b]++;
    }

    priority_queue<int, vector<int>, greater<int>> pq;
    for (int i = 1; i <= n; ++i) {
        if (indeg[i] == 0) pq.push(i);
    }

    vector<int> order;
    order.reserve(n);
    while (!pq.empty()) {
        int u = pq.top();
        pq.pop();
        order.push_back(u);
        for (int v : adj[u]) {
            if (--indeg[v] == 0) pq.push(v);
        }
    }

    if ((int)order.size() < n) {
        cout << "CYCLE\n";
    } else {
        string out;
        out.reserve(n * 7);
        for (int i = 0; i < n; ++i) {
            if (i) out.push_back(' ');
            out += to_string(order[i]);
        }
        out.push_back('\n');
        cout << out;
    }
    return 0;
}
```