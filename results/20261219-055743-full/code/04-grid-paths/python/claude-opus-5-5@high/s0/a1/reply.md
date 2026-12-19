The program runs a breadth-first search one distance level at a time and counts paths as it goes.

1. **Padding:** the grid is surrounded by a border of walls and stored as one flat array. This means neighbour lookups never need bounds checks.
2. **Distances:** each free cell starts unvisited (`-1`) and each wall is marked `-2`, so a single comparison handles both cases.
3. **Counting:** when a cell at distance `d` reaches a neighbour, there are two cases.
   - If the neighbour is unvisited, it gets distance `d+1` and this cell's count.
   - If it already has distance `d+1`, this cell's count is added to it.
4. **Modulo:** after each level, the new cells' counts are reduced modulo 1 000 000 007, so the numbers stay small.
5. **Stopping:** the search ends once `E` has a distance, since that level is already fully processed, or when there are no more cells to reach.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    H = int(data[0]); W = int(data[1])
    rows = data[2:2 + H]
    W2 = W + 2
    parts = [b'#' * W2]
    for r in rows:
        r = r.strip()
        if len(r) < W:
            r = r + b'#' * (W - len(r))
        parts.append(b'#' + r[:W] + b'#')
    parts.append(b'#' * W2)
    g = b''.join(parts)
    s = g.find(b'S')
    e = g.find(b'E')
    dist = [-2 if ch == 35 else -1 for ch in g]
    N = len(g)
    cnt = [0] * N
    M = 1000000007
    dist[s] = 0
    cnt[s] = 1
    frontier = [s]
    d = 0
    while frontier and dist[e] == -1:
        nd = d + 1
        nxt = []
        app = nxt.append
        for u in frontier:
            c = cnt[u]
            for v in (u - 1, u + 1, u - W2, u + W2):
                dv = dist[v]
                if dv == -1:
                    dist[v] = nd
                    cnt[v] = c
                    app(v)
                elif dv == nd:
                    cnt[v] += c
        for v in nxt:
            cnt[v] %= M
        frontier = nxt
        d = nd
    if dist[e] < 0:
        print("-1 0")
    else:
        print(dist[e], cnt[e] % M)

main()
```