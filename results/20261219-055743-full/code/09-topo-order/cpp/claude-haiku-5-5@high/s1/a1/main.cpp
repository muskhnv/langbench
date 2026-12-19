#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    int n, m;
    if (!(cin >> n >> m)) return 0;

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
        for (int u : adj[v]) {
            if (--indeg[u] == 0) pq.push(u);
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
