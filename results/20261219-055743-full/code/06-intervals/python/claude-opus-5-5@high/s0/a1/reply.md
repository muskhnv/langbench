Sort the intervals by their left end, then sweep through them in order:

- Keep the interval currently being built, `[cl, cr)`.
- If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches, so extend `cr` to `max(cr, r)`.
- Otherwise, save `[cl, cr)` as finished and start a new interval from the current one.

Python integers have arbitrary precision, so values up to 10^18 and their total length need no special handling.

When `n = 0`, the program prints `0` and then a total length of `0`. Reading all input at once with `sys.stdin.buffer` keeps it fast for 200 000 lines.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        print(0)
        print(0)
        return
    n = int(data[0])
    vals = list(map(int, data[1:1 + 2 * n]))
    iv = sorted(zip(vals[0::2], vals[1::2]))
    res = []
    if iv:
        cl, cr = iv[0]
        for l, r in iv[1:]:
            if l <= cr:
                if r > cr:
                    cr = r
            else:
                res.append((cl, cr))
                cl, cr = l, r
        res.append((cl, cr))
    out = [str(len(res))]
    total = 0
    for l, r in res:
        out.append(f"{l} {r}")
        total += r - l
    out.append(str(total))
    sys.stdout.write("\n".join(out) + "\n")

main()
```