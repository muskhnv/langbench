This sorts the intervals by left endpoint and sweeps once, extending the current merged interval whenever the next `l` is at most its right end. Touching intervals like `[1, 3)` and `[3, 5)` merge because the comparison is `<=`. The total length is the sum of the merged lengths.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        sys.stdout.write("0\n0\n")
        return
    n = int(data[0])
    vals = list(map(int, data[1:1 + 2 * n]))
    pairs = sorted(zip(vals[0::2], vals[1::2]))
    merged = []
    for l, r in pairs:
        if merged and l <= merged[-1][1]:
            if r > merged[-1][1]:
                merged[-1][1] = r
        else:
            merged.append([l, r])
    out = [str(len(merged))]
    total = 0
    for l, r in merged:
        out.append(f"{l} {r}")
        total += r - l
    out.append(str(total))
    sys.stdout.write("\n".join(out) + "\n")

main()
```