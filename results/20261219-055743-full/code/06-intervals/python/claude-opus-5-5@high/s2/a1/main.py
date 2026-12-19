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
