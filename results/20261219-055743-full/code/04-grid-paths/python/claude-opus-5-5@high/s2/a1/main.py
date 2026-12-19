import sys

def main():
    data = sys.stdin.buffer.read().split()
    H = int(data[0]); W = int(data[1])
    rows = data[2:2 + H]
    Wp = W + 2
    pad = b'#' * Wp
    parts = [pad]
    for r in rows:
        r = r.strip()
        if len(r) < W:
            r = r + b'#' * (W - len(r))
        parts.append(b'#' + r[:W] + b'#')
    parts.append(pad)
    g = b''.join(parts)
    s = g.find(b'S')
    e = g.find(b'E')
    MOD = 1000000007
    dist = [-2 if c == 35 else -1 for c in g]
    cnt = [0] * len(g)
    dist[s] = 0
    cnt[s] = 1
    frontier = [s]
    d = 0
    while frontier and dist[e] == -1:
        nd = d + 1
        nxt = []
        app = nxt.append
        for u in frontier:
            c = cnt[u] % MOD
            for v in (u - 1, u + 1, u - Wp, u + Wp):
                dv = dist[v]
                if dv == -1:
                    dist[v] = nd
                    cnt[v] = c
                    app(v)
                elif dv == nd:
                    cnt[v] += c
        frontier = nxt
        d = nd
    if dist[e] < 0:
        print("-1 0")
    else:
        print(dist[e], cnt[e] % MOD)

main()
