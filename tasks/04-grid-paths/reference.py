import sys
from collections import deque

MOD = 1_000_000_007


def solve(data: str) -> str:
    lines = data.split("\n")
    h, w = map(int, lines[0].split())
    grid = lines[1:1 + h]
    flat = "".join(row[:w] for row in grid)
    s, e = flat.index("S"), flat.index("E")
    dist = [-1] * (h * w)
    ways = [0] * (h * w)
    dist[s], ways[s] = 0, 1
    q = deque([s])
    while q:
        v = q.popleft()
        r, c = divmod(v, w)
        for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= nr < h and 0 <= nc < w:
                u = nr * w + nc
                if flat[u] == "#":
                    continue
                if dist[u] == -1:
                    dist[u] = dist[v] + 1
                    ways[u] = ways[v]
                    q.append(u)
                elif dist[u] == dist[v] + 1:
                    ways[u] = (ways[u] + ways[v]) % MOD
    if dist[e] == -1:
        return "-1 0\n"
    return f"{dist[e]} {ways[e]}\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
