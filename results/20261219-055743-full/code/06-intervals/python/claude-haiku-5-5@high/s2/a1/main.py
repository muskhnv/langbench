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
