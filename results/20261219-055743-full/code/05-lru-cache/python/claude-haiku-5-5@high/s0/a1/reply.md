This uses an `OrderedDict` as the LRU structure. The least recently used key sits at the front and the most recently used at the back. `move_to_end` makes updates O(1), so 500,000 operations run comfortably. Input is read as tokens so each operation is parsed by its fixed arity (`PUT` takes two arguments, `GET` one).

```python
import sys
from collections import OrderedDict


def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        return
    C = int(data[0])
    Q = int(data[1]) if len(data) > 1 else 0
    idx = 2
    n = len(data)
    od = OrderedDict()
    out = []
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
                out.append(str(od[k]))
                od.move_to_end(k)
            else:
                out.append("NONE")
    if od:
        out.append("STATE " + " ".join(str(k) for k in reversed(od)))
    else:
        out.append("STATE")
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
```