Sort the intervals by their left end and sweep once, keeping one current merged interval. For each next interval:
- If it starts at or before the current right end, it overlaps or touches, so extend the right end to the larger of the two.
- Otherwise, close the current interval and start a new one.

Because the check is `l <= r`, touching intervals like `[1, 3)` and `[3, 5)` merge.

Python integers have arbitrary precision, so the ±10^18 bounds cause no overflow. For n = 0 the output is `0` followed by a total length of `0`.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        print(0)
        print(0)
        return
    n = int(data[0])
    ivs = []
    for i in range(n):
        l = int(data[1 + 2 * i])
        r = int(data[2 + 2 * i])
        ivs.append((l, r))
    ivs.sort()
    merged = []
    for l, r in ivs:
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