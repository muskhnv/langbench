Python's dict keeps insertion order, so it can act as the LRU list:

- **Order:** the oldest key is first and the most recently used key is last.
- **Touching a key** (making it most recently used): pop it and re-insert it, which moves it to the end. This costs O(1) amortized.
- **Eviction:** take `next(iter(d))` to get the least recently used key. Repeated deletions from the front of a dict leave dummy slots, so iterating from the start could slow down. CPython keeps an internal hint for this, and the table is rebuilt on resize, so with these limits it should be fine.
- **Alternative:** `collections.OrderedDict` with `move_to_end` and `popitem(last=False)` is guaranteed O(1). It is a C implementation and fast enough, so I use it to be safe.

**Parsing:** read all tokens at once, then walk through the operations with an index.

**Edge case for `PUT`:** if `k` is already present, update its value and move it to the end. Otherwise, if the cache size is at least `C`, evict first, then insert.

**Values:** keep keys and values as integers. Printing a value gives its canonical form (for example, `-0` would print as `0`). Comparing keys as ints is necessary anyway, because `"01"` and `"1"` would be different strings.

**Output:** `STATE` lists the keys from most to least recently used, which is the dict reversed.

```python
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
```