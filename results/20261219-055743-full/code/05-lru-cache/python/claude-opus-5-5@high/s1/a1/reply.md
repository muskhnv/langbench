Since Python 3.7 a plain `dict` keeps insertion order, so it can act as the LRU list:

- **Recency:** deleting a key and re-inserting it moves it to the end (most recently used).
- **Eviction:** the first key in the dict is the least recently used. `next(iter(d))` finds it in O(1) amortized. Repeated deletions from the front can leave empty slots, but CPython tracks where to start scanning, so this stays fast.
- **State line:** `reversed(d)` lists keys from most to least recently used.

**Keys and values.** Both fit in 64-bit integers, so they are converted with `int`. This makes forms like "01" and "1" the same key. Output uses `str(int)`, which prints the canonical form.

**Edge cases.**
- If Q = 0, only `STATE` is printed.
- Input is read token by token. Each operation is followed by 2 tokens (`PUT`) or 1 token (`GET`).

```python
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
```