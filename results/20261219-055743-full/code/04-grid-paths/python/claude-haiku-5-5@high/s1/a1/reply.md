This is a breadth-first search over a padded flat grid. Walls are marked with a sentinel distance so they are never entered. Path counts are accumulated level by level, and the search stops once a full level containing `E` has been expanded, which guarantees `E`'s count is complete.

```python
import sys

def main():
    MOD = 1000000007
    data = sys.stdin.buffer.read().split()
    H = int(data[0]); W = int(data[1])
    rows = data[2:2 + H]
    Wp = W + 2
    N = (H + 2) * Wp
    g = bytearray(b'#' * N)
    S = -1
    E = -1
    for i in range(H):
        row = rows[i]
        base = (i + 1) * Wp + 1
        g[base:base + W] = row[:W]
        if S < 0:
            j = row.find(b'S')
            if j >= 0:
                S = base + j
        if E < 0:
            j = row.find(b'E')
            if j >= 0:
                E = base + j
    # -2 for walls, -1 for free (unvisited)
    dist = [-1 if c != 35 else -2 for c in g]
    cnt = [0] * N
    dist[S] = 0
    cnt[S] = 1
    frontier = [S]
    d = 0
    while frontier and dist[E] == -1:
        nd = d + 1
        nxt = []
        app = nxt.append
        for u in frontier:
            cu = cnt[u]
            for v in (u + 1, u - 1, u + Wp, u - Wp):
                dv = dist[v]
                if dv == -1:
                    dist[v] = nd
                    cnt[v] = cu
                    app(v)
                elif dv == nd:
                    cnt[v] = (cnt[v] + cu) % MOD
        frontier = nxt
        d = nd
    if dist[E] < 0:
        sys.stdout.write("-1 0\n")
    else:
        sys.stdout.write(f"{dist[E]} {cnt[E] % MOD}\n")

main()
```