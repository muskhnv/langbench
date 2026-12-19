import sys
def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        return
    C = int(data[0]); Q = int(data[1])
    d = {}
    out = []
    idx = 2
    for _ in range(Q):
        op = data[idx]
        if op == b'PUT':
            k = int(data[idx+1]); v = int(data[idx+2]); idx += 3
            if k in d:
                del d[k]
                d[k] = v
            else:
                if len(d) >= C:
                    old = next(iter(d))
                    del d[old]
                    out.append("EVICT " + str(old))
                d[k] = v
        else:
            k = int(data[idx+1]); idx += 2
            if k in d:
                v = d.pop(k)
                d[k] = v
                out.append(str(v))
            else:
                out.append("NONE")
    keys = list(d.keys())
    keys.reverse()
    if keys:
        out.append("STATE " + " ".join(map(str, keys)))
    else:
        out.append("STATE")
    sys.stdout.write("\n".join(out) + "\n")
main()
