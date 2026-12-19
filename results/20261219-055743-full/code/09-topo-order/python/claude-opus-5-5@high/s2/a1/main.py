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
