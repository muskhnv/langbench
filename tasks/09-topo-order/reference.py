import heapq
import sys


def solve(data: str) -> str:
    nums = list(map(int, data.split()))
    n, m = nums[0], nums[1]
    adj: list[list[int]] = [[] for _ in range(n + 1)]
    indeg = [0] * (n + 1)
    for i in range(m):
        a, b = nums[2 + 2 * i], nums[3 + 2 * i]
        adj[a].append(b)
        indeg[b] += 1
    heap = [v for v in range(1, n + 1) if indeg[v] == 0]
    heapq.heapify(heap)
    order = []
    while heap:
        v = heapq.heappop(heap)
        order.append(v)
        for u in adj[v]:
            indeg[u] -= 1
            if indeg[u] == 0:
                heapq.heappush(heap, u)
    if len(order) < n:
        return "CYCLE\n"
    return " ".join(map(str, order)) + "\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
