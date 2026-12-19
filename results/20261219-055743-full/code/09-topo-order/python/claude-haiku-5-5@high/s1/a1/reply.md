This uses Kahn's algorithm with a min-heap. Tasks with no remaining prerequisites sit in the heap, and the smallest available task is always taken next, which gives the lexicographically smallest order. Repeated edges work because in-degrees count every edge. A self-loop `a = a` keeps that task's in-degree above zero forever, so it is reported as `CYCLE`. If fewer than `n` tasks are output, a cycle exists.

```python
import sys, heapq

def main():
    data = sys.stdin.buffer.read().split()
    n = int(data[0])
    m = int(data[1])
    adj = [[] for _ in range(n + 1)]
    indeg = [0] * (n + 1)
    idx = 2
    for _ in range(m):
        a = int(data[idx])
        b = int(data[idx + 1])
        idx += 2
        adj[a].append(b)
        indeg[b] += 1
    heap = [i for i in range(1, n + 1) if indeg[i] == 0]
    heapq.heapify(heap)
    res = []
    while heap:
        u = heapq.heappop(heap)
        res.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                heapq.heappush(heap, v)
    if len(res) < n:
        sys.stdout.write("CYCLE\n")
    else:
        sys.stdout.write(" ".join(map(str, res)) + "\n")

main()
```