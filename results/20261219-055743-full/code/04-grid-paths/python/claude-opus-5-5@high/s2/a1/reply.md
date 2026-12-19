The approach is a level-by-level breadth-first search that records each cell's distance from `S` and its number of shortest paths.

1. **Padding:** the grid is stored as one flat array, padded with a border of walls. Neighbours are then simply `u±1` and `u±(W+2)`, with no bounds checks needed.
2. **Level processing:** when expanding a cell `u` at distance `d`, each free neighbour `v` is handled in one of two ways.
   - If `v` is unvisited, it gets distance `d+1`, inherits `u`'s count, and joins the next level.
   - If `v` already has distance `d+1`, `u`'s count is added to `v`'s count. Every shortest path to `v` must come from a cell one level closer, so summing over those cells counts all of them.
3. **Modulo handling:** during a level, a cell receives at most 4 additions, so its count stays small. The modulo is applied when the count is read in the next level and once more at output.
4. **Early stop:** the search stops as soon as `E`'s level has been fully assigned.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    H = int(data[0]); W = int(data[1])
    rows = data[2:2 + H]
    Wp = W + 2
    pad = b'#' * Wp
    parts = [pad]
    for r in rows:
        r = r.strip()
        if len(r) < W:
            r = r + b'#' * (W - len(r))
        parts.append(b'#' + r[:W] + b'#')
    parts.append(pad)
    g = b''.join(parts)
    s = g.find(b'S')
    e = g.find(b'E')
    MOD = 1000000007
    dist = [-2 if c == 35 else -1 for c in g]
    cnt = [0] * len(g)
    dist[s] = 0
    cnt[s] = 1
    frontier = [s]
    d = 0
    while frontier and dist[e] == -1:
        nd = d + 1
        nxt = []
        app = nxt.append
        for u in frontier:
            c = cnt[u] % MOD
            for v in (u - 1, u + 1, u - Wp, u + Wp):
                dv = dist[v]
                if dv == -1:
                    dist[v] = nd
                    cnt[v] = c
                    app(v)
                elif dv == nd:
                    cnt[v] += c
        frontier = nxt
        d = nd
    if dist[e] < 0:
        print("-1 0")
    else:
        print(dist[e], cnt[e] % MOD)

main()
```