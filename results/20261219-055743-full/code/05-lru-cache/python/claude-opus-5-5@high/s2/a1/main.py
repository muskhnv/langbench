import sys
from collections import OrderedDict

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        print("STATE")
        return
    C = int(data[0]); Q = int(data[1])
    d = OrderedDict()
    out = []
    idx = 2
    mte = d.move_to_end
    for _ in range(Q):
        op = data[idx]
        if op == b"PUT":
            k = int(data[idx+1]); v = int(data[idx+2])
            idx += 3
            if k in d:
                d[k] = v
                mte(k)
            else:
                if len(d) >= C:
                    ek, _ = d.popitem(last=False)
                    out.append("EVICT " + str(ek))
                d[k] = v
        else:
            k = int(data[idx+1])
            idx += 2
            if k in d:
                mte(k)
                out.append(str(d[k]))
            else:
                out.append("NONE")
    keys = [str(k) for k in reversed(d)]
    if keys:
        out.append("STATE " + " ".join(keys))
    else:
        out.append("STATE")
    sys.stdout.write("\n".join(out) + "\n")

main()
