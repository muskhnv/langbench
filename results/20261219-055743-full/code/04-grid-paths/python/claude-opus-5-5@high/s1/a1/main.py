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
