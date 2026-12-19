This uses an `OrderedDict` as the LRU structure: `move_to_end` marks a key as most recently used, and `popitem(last=False)` evicts the least recently used key. Input is tokenized in one pass, and output is collected and written once to keep it fast for 500,000 operations.

```python
import sys
from collections import OrderedDict


def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        return
    C = int(data[0])
    Q = int(data[1])
    idx = 2
    od = OrderedDict()
    out = []
    n = len(data)
    for _ in range(Q):
        if idx >= n:
            break
        op = data[idx]
        if op == b'PUT':
            k = int(data[idx + 1])
            v = int(data[idx + 2])
            idx += 3
            if k in od:
                od[k] = v
                od.move_to_end(k)
            else:
                if len(od) >= C:
                    ek, _ = od.popitem(last=False)
                    out.append("EVICT " + str(ek))
                od[k] = v
        else:
            # GET
            k = int(data[idx + 1])
            idx += 2
            if k in od:
                od.move_to_end(k)
                out.append(str(od[k]))
            else:
                out.append("NONE")
    if od:
        out.append("STATE " + " ".join(str(k) for k in reversed(od)))
    else:
        out.append("STATE")
    sys.stdout.write("\n".join(out) + "\n")


main()
```