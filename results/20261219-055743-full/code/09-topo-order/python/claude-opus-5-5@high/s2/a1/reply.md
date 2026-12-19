Use Kahn's algorithm with a min-heap: at each step, output the smallest task that has no remaining unmet dependencies.

- Repeated constraints are fine. Each copy adds one to the target's in-degree, and each copy is removed once when the source is output.
- A self-loop `a a` gives task `a` an in-degree that can never drop to zero. That task is never output, so the order comes out short and we print `CYCLE`.
- If fewer than `n` tasks are output, a cycle exists and the answer is `CYCLE`.
- The cost is O((n + m) log n).

```python
import sys, heapq

def main():
    data = sys.stdin.buffer.read().split()
    n = int(data[0]); m = int(data[1])
    adj = [[] for _ in range(n + 1)]
    indeg = [0] * (n + 1)
    idx = 2
    for _ in range(m):
        a = int(data[idx]); b = int(data[idx + 1]); idx += 2
        adj[a].append(b)
        indeg[b] += 1
    heap = [i for i in range(1, n + 1) if indeg[i] == 0]
    heapq.heapify(heap)
    res = []
    push = heapq.heappush
    pop = heapq.heappop
    while heap:
        u = pop(heap)
        res.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                push(heap, v)
    if len(res) < n:
        sys.stdout.write("CYCLE\n")
    else:
        sys.stdout.write(" ".join(map(str, res)) + "\n")

main()
```