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
