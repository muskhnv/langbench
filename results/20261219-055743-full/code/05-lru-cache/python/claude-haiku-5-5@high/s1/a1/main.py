import sys
from collections import OrderedDict

def main():
    data = sys.stdin.buffer.read().split()
    C = int(data[0])
    Q = int(data[1])
    cache = OrderedDict()
    out = []
    i = 2
    for _ in range(Q):
        op = data[i]
        if op == b'PUT':
            k = int(data[i + 1])
            v = int(data[i + 2])
            i += 3
            if k in cache:
                cache[k] = v
                cache.move_to_end(k)
            else:
                if len(cache) >= C:
                    ek, _ = cache.popitem(last=False)
                    out.append("EVICT %d" % ek)
                cache[k] = v
        else:
            k = int(data[i + 1])
            i += 2
            if k in cache:
                out.append(str(cache[k]))
                cache.move_to_end(k)
            else:
                out.append("NONE")
    state = "STATE" + "".join(" " + str(k) for k in reversed(cache))
    out.append(state)
    sys.stdout.write("\n".join(out) + "\n")

main()
