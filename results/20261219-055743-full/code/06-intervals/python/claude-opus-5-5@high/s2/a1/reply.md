Sort the intervals by left endpoint and sweep through them once:

- Keep a current merged interval `[cl, cr)`.
- If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches, so extend `cr` to `max(cr, r)`.
- Otherwise, save the current interval and start a new one at `[l, r)`.
- At the end, save the last interval.

The total length is the sum of `r - l` over the merged intervals. Python integers are arbitrary precision, so values up to 10^18 cause no overflow.

When `n = 0`, the program prints `0` for the count, no interval lines, then `0` for the total length.

Input is read all at once with `sys.stdin.buffer` so that 200 000 lines are handled quickly.

```python
import sys

def main():
    data = sys.stdin.buffer.read().split()
    if not data:
        print(0)
        print(0)
        return
    n = int(data[0])
    ls = data[1:1+2*n:2]
    rs = data[2:2+2*n:2]
    iv = sorted(zip(map(int, ls), map(int, rs)))
    res = []
    total = 0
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
    for l, r in res:
        out.append(f"{l} {r}")
        total += r - l
    out.append(str(total))
    sys.stdout.write("\n".join(out) + "\n")

main()
```