## Approach

Sort the intervals by their left endpoint, then sweep through them while keeping one current merged interval `[cl, cr)`:

- If the next interval's `l` is at most `cr`, it overlaps or touches the current one, so extend `cr` to `max(cr, r)`.
- Otherwise, close the current interval and start a new one.

Touching intervals such as `[1, 3)` and `[3, 5)` merge because the condition uses `<=`. The total length is the sum of `r - l` over the merged intervals. For `n = 0`, the output is `0` followed by `0`.

Input is read in one pass from the byte buffer and split into tokens. Sorting 200 000 pairs is fast enough in Python.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        sys.stdout.write("0\n0\n")
        return
    n = int(data[0])
    intervals = []
    idx = 1
    for _ in range(n):
        l = int(data[idx])
        r = int(data[idx + 1])
        idx += 2
        intervals.append((l, r))
    intervals.sort()

    merged = []
    cl = None
    cr = None
    for l, r in intervals:
        if cl is None:
            cl, cr = l, r
        elif l <= cr:
            if r > cr:
                cr = r
        else:
            merged.append((cl, cr))
            cl, cr = l, r
    if cl is not None:
        merged.append((cl, cr))

    total = 0
    out = [str(len(merged))]
    for l, r in merged:
        out.append(f"{l} {r}")
        total += r - l
    out.append(str(total))
    sys.stdout.write("\n".join(out) + "\n")

main()
```