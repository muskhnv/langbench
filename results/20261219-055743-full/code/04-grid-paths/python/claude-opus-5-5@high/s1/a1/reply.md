This uses a breadth-first search (BFS) that tracks, for every cell, its distance from `S` and how many shortest paths reach it.

**Approach**

1. **Padding.** The grid is surrounded by a border of walls and stored as a flat array. Bounds checks are then unnecessary; the four neighbours of cell `u` are `u-1`, `u+1`, `u-Wp` and `u+Wp`, where `Wp = W + 2`.
2. **BFS with counting.** When cell `u` at distance `d` looks at a free neighbour `v`:
   - If `v` is unvisited, set `dist[v] = d+1` and `cnt[v] = cnt[u]`, then enqueue `v`.
   - If `dist[v] == d+1`, then `u` is another shortest-path predecessor of `v`, so add `cnt[u]` to `cnt[v]`.
3. **Why the counts are correct.** BFS processes every cell at distance `d` before any cell at distance `d+1`. So when a cell is dequeued, all of its predecessors have already added to its count, and the count is final.
4. **Modulo.** Each count is reduced modulo 1 000 000 007 when its cell is dequeued. A cell has at most 4 predecessors, so the values stay small.
5. **Early stop.** The search stops as soon as `E` is dequeued, because its count is final at that point. If `E` is never reached, the program prints `-1 0`.

The running time is O(H·W).

```python
import sys

def main():
    data = sys.stdin.buffer.read().split(b"\n")
    first = data[0].split()
    H = int(first[0]); W = int(first[1])
    Wp = W + 2
    N = (H + 2) * Wp
    free = bytearray(N)
    table = bytearray(range(256))
    for i in range(256):
        table[i] = 1
    table[ord('#')] = 0
    table = bytes(table)
    s = -1
    e = -1
    li = 1
    r = 0
    while r < H:
        line = data[li].rstrip(b"\r")
        li += 1
        if len(line) == 0 and W > 0:
            # skip empty lines (robustness)
            continue
        line = line[:W]
        base = (r + 1) * Wp + 1
        free[base:base + W] = line.translate(table)
        si = line.find(b"S")
        if si >= 0:
            s = base + si
        ei = line.find(b"E")
        if ei >= 0:
            e = base + ei
        r += 1
    M = 1000000007
    dist = [-1] * N
    cnt = [0] * N
    dist[s] = 0
    cnt[s] = 1
    q = [s]
    for u in q:
        if u == e:
            break
        du = dist[u] + 1
        c = cnt[u] % M
        for v in (u - 1, u + 1, u - Wp, u + Wp):
            if free[v]:
                dv = dist[v]
                if dv < 0:
                    dist[v] = du
                    cnt[v] = c
                    q.append(v)
                elif dv == du:
                    cnt[v] += c
    if e < 0 or dist[e] < 0:
        print("-1 0")
    else:
        print(dist[e], cnt[e] % M)

main()
```