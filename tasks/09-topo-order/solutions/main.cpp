#include <algorithm>
#include <cctype>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <queue>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>
using namespace std;
int main() {
    int n, m;
    if (scanf("%d %d", &n, &m) != 2) return 0;
    vector<int> head(n + 1, -1), nxt(m), to(m), indeg(n + 1, 0);
    for (int i = 0; i < m; ++i) {
        int a, b;
        scanf("%d %d", &a, &b);
        to[i] = b; nxt[i] = head[a]; head[a] = i; indeg[b]++;
    }
    priority_queue<int, vector<int>, greater<int>> pq;
    for (int v = 1; v <= n; ++v) if (!indeg[v]) pq.push(v);
    vector<int> order; order.reserve(n);
    while (!pq.empty()) {
        int v = pq.top(); pq.pop();
        order.push_back(v);
        for (int e = head[v]; e != -1; e = nxt[e]) if (--indeg[to[e]] == 0) pq.push(to[e]);
    }
    if ((int)order.size() != n) { puts("CYCLE"); return 0; }
    string out;
    out.reserve(n * 7);
    for (int i = 0; i < n; ++i) { if (i) out += ' '; out += to_string(order[i]); }
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
}
