import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        return
    C = int(data[0]); Q = int(data[1])
    d = {}
    out = []
    pos = 2
    for _ in range(Q):
        op = data[pos]
        if op == b'PUT':
            k = int(data[pos+1]); v = int(data[pos+2])
            pos += 3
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
            k = int(data[pos+1])
            pos += 2
            if k in d:
                v = d.pop(k)
                d[k] = v
                out.append(str(v))
            else:
                out.append("NONE")
    if d:
        out.append("STATE " + " ".join(map(str, reversed(d))))
    else:
        out.append("STATE")
    sys.stdout.write("\n".join(out) + "\n")

main()
