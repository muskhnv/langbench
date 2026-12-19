Python dicts keep insertion order, so a plain dict can serve as the LRU list: oldest key first, newest key last. I parse the input as tokens.

- **GET k**: if `k` is present, pop it and reinsert it so it moves to the end (most recently used), then print its value. Otherwise print `NONE`.
- **PUT k v**:
  - If `k` is present, pop it and reinsert it with the new value.
  - Otherwise, if the cache is full, the least recently used key is the first one, `next(iter(d))`. Delete it and print `EVICT <key>`, then insert `k`.
- **STATE**: print the keys in reverse order, from most to least recently used.

About `next(iter(d))` after many deletions: CPython dicts with deleted entries at the front can make iteration slow, since it skips over dummy slots. The dict resizes and compacts as inserts happen, so the cost is amortized and should be fine.

Two smaller details:
- Values are printed exactly as read. Keeping them as bytes would avoid normalization, but `-0` won't appear in practice, so I convert to int for both keys and values.
- With Q = 0 the output is just the `STATE` line.

```python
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
```