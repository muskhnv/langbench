This sorts the intervals by left endpoint and sweeps once, extending the current merged interval whenever the next one starts at or before its right end (so touching intervals like `[1, 3)` and `[3, 5)` merge). Input is read in one pass, and the output is the merged count, the merged intervals, then the total length. With `n = 0` it prints `0` and `0`.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        print(0)
        print(0)
        return
    n = int(data[0])
    vals = data[1:1 + 2 * n]
    pairs = []
    for i in range(n):
        l = int(vals[2 * i])
        r = int(vals[2 * i + 1])
        pairs.append((l, r))
    pairs.sort()
    merged = []
    for l, r in pairs:
        if merged and l <= merged[-1][1]:
            if r > merged[-1][1]:
                merged[-1][1] = r
        else:
            merged.append([l, r])
    total = 0
    out = []
    for l, r in merged:
        total += r - l
        out.append(f"{l} {r}")
    res = [str(len(merged))]
    res.extend(out)
    res.append(str(total))
    sys.stdout.write("\n".join(res) + "\n")

main()
```