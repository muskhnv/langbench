This is a lexicographically smallest topological sort, which Kahn's algorithm solves with a min-heap. Start with all tasks that have no unmet prerequisites, always take the smallest available one, and decrement the in-degree of its successors. Repeated edges work naturally because in-degrees count multiplicities. A self-loop `a = a` keeps that task's in-degree above zero forever, so it is correctly reported as `CYCLE`. If fewer than `n` tasks are emitted, a cycle exists.

The complexity is O((n + m) log n).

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
    for (int v = 1; v <= n; ++v) {
        if (indeg[v] == 0) pq.push(v);
    }

    vector<int> order;
    order.reserve(n);
    while (!pq.empty()) {
        int v = pq.top();
        pq.pop();
        order.push_back(v);
        for (int w : adj[v]) {
            if (--indeg[w] == 0) pq.push(w);
        }
    }

    if ((int)order.size() < n) {
        cout << "CYCLE\n";
        return 0;
    }

    string out;
    out.reserve(n * 7);
    for (int i = 0; i < n; ++i) {
        if (i) out.push_back(' ');
        out += to_string(order[i]);
    }
    out.push_back('\n');
    cout << out;
    return 0;
}
```