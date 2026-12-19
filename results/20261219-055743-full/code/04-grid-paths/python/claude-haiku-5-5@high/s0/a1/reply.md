This is a breadth-first search over the grid, with a padded border of walls so neighbour checks need no bounds tests. Each cell's shortest-path count is accumulated from its predecessors one BFS layer back, modulo 1 000 000 007. The grid is read row by row and converted to a free/wall array with `bytes.translate`, which keeps the pure-Python loop fast for up to 10^6 cells. I haven't run it against the sample.

```python
import sys

def main():
    data = sys.stdin.read().split()
    H = int(data[0]); W = int(data[1])
    rows = data[2:2 + H]
    MOD = 1000000007
    W2 = W + 2
    N = (H + 2) * W2
    free = bytearray(N)
    # translation table: '#' -> 0, everything else -> 1
    tbl = bytes(0 if c == 35 else 1 for c in range(256))
    s = -1
    e = -1
    for i in range(H):
        row = rows[i]
        base = (i + 1) * W2 + 1
        free[base:base + W] = row.encode('ascii', 'replace').translate(tbl)
        p = row.find('S')
        if p >= 0:
            s = base + p
        p = row.find('E')
        if p >= 0:
            e = base + p

    if s < 0 or e < 0:
        print("-1 0")
        return

    dist = [-1] * N
    cnt = [0] * N
    dist[s] = 0
    cnt[s] = 1
    queue = [s]
    qi = 0
    while qi < len(queue):
        u = queue[qi]
        qi += 1
        du = dist[u] + 1
        cu = cnt[u]
        for v in (u - 1, u + 1, u - W2, u + W2):
            if free[v]:
                dv = dist[v]
                if dv == -1:
                    dist[v] = du
                    cnt[v] = cu
                    queue.append(v)
                elif dv == du:
                    cnt[v] = (cnt[v] + cu) % MOD

    if dist[e] == -1:
        print("-1 0")
    else:
        print(dist[e], cnt[e] % MOD)

main()
```