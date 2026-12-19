This is a BFS from `S` over a padded grid, so neighbour lookups never leave the array. Each cell's path count is the sum of counts from its predecessors one level closer, taken modulo 1 000 000 007. Because every node at distance d is dequeued before any node at distance d+1, a node's count is final by the time it is expanded. The whole BFS is O(H·W), about 10⁶ cells.

```python
import sys

def main():
    MOD = 1000000007
    data = sys.stdin.buffer.read().split()
    H = int(data[0]); W = int(data[1])
    rows = data[2:2 + H]
    W2 = W + 2
    N = (H + 2) * W2
    wall = bytearray([1]) * N
    tbl = bytes.maketrans(b'#.SE', b'\x01\x00\x00\x00')
    s = -1
    e = -1
    for i in range(H):
        row = rows[i]
        base = (i + 1) * W2 + 1
        wall[base:base + W] = row[:W].translate(tbl)
        p = row.find(b'S')
        if p != -1:
            s = base + p
        p = row.find(b'E')
        if p != -1:
            e = base + p
    if s < 0 or e < 0:
        print("-1 0")
        return
    dist = [-1] * N
    cnt = [0] * N
    dist[s] = 0
    cnt[s] = 1
    q = [s]
    W_ = W2
    for u in q:
        du = dist[u] + 1
        cu = cnt[u]
        for v in (u - 1, u + 1, u - W_, u + W_):
            if wall[v]:
                continue
            dv = dist[v]
            if dv == -1:
                dist[v] = du
                cnt[v] = cu
                q.append(v)
            elif dv == du:
                cnt[v] = (cnt[v] + cu) % MOD
    if dist[e] == -1:
        print("-1 0")
    else:
        print(dist[e], cnt[e] % MOD)

main()
```