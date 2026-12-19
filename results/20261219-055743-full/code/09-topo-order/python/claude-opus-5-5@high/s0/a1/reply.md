Use Kahn's algorithm with a min-heap: at each step, output the smallest task that has no remaining unmet dependencies. Taking the smallest available task at every position gives the lexicographically smallest order.

Details:
- Repeated constraints are kept as separate edges. Each copy adds one to the in-degree and is removed once, so duplicates are handled correctly.
- A self-loop `a = a` gives task `a` an in-degree that never reaches zero. That task is never output, so the order ends up shorter than `n`.
- If fewer than `n` tasks are output, a cycle exists and the answer is `CYCLE`.

Implementation notes:
- Read all input at once for speed.
- Store the graph as CSR-style adjacency arrays rather than lists of lists.

```python
import sys, heapq

def main():
    data = sys.stdin.buffer.read().split()
    n = int(data[0]); m = int(data[1])
    indeg = [0] * (n + 1)
    cnt = [0] * (n + 2)
    A = data[2:2 + 2 * m:2]
    B = data[3:3 + 2 * m:2]
    A = list(map(int, A))
    B = list(map(int, B))
    for a in A:
        cnt[a] += 1
    for b in B:
        indeg[b] += 1
    start = [0] * (n + 2)
    s = 0
    for i in range(1, n + 1):
        start[i] = s
        s += cnt[i]
    start[n + 1] = s
    pos = start[:]
    adj = [0] * m
    for i in range(m):
        a = A[i]
        adj[pos[a]] = B[i]
        pos[a] += 1
    heap = [i for i in range(1, n + 1) if indeg[i] == 0]
    heapq.heapify(heap)
    res = []
    push = heapq.heappush
    pop = heapq.heappop
    while heap:
        u = pop(heap)
        res.append(u)
        for j in range(start[u], start[u + 1]):
            v = adj[j]
            indeg[v] -= 1
            if indeg[v] == 0:
                push(heap, v)
    if len(res) < n:
        sys.stdout.write("CYCLE\n")
    else:
        sys.stdout.write(" ".join(map(str, res)) + "\n")

main()
```