import sys, re

def main():
    data = sys.stdin.buffer.read().decode('ascii', errors='replace')
    if data.endswith('\n'):
        data = data[:-1]
    n = len(data)
    field_re = re.compile(r'"((?:[^"]|"")*)"|([^,\n"]*)')
    int_re = re.compile(r'-?[0-9]+')
    intmatch = int_re.fullmatch

    header = None
    ncols = 0
    cnt = []
    isint = []
    mn = []
    mx = []
    sm = []
    ml = []

    pos = 0
    fields = []
    match = field_re.match

    def process(rec):
        for i, v in enumerate(rec):
            L = len(v)
            if L == 0:
                continue
            cnt[i] += 1
            if L > ml[i]:
                ml[i] = L
            if isint[i]:
                if intmatch(v):
                    x = int(v)
                    if mn[i] is None or x < mn[i]:
                        mn[i] = x
                    if mx[i] is None or x > mx[i]:
                        mx[i] = x
                    sm[i] += x
                else:
                    isint[i] = False

    if n == 0 and False:
        return
    while True:
        m = match(data, pos)
        g1 = m.group(1)
        if g1 is not None:
            v = g1.replace('""', '"')
        else:
            v = m.group(2)
        fields.append(v)
        pos = m.end()
        if pos >= n:
            rec = fields
            if header is None:
                header = rec
                ncols = len(rec)
                cnt = [0]*ncols; isint = [True]*ncols; mn = [None]*ncols
                mx = [None]*ncols; sm = [0]*ncols; ml = [0]*ncols
            else:
                process(rec)
            break
        c = data[pos]
        pos += 1
        if c == ',':
            continue
        # newline
        rec = fields
        fields = []
        if header is None:
            header = rec
            ncols = len(rec)
            cnt = [0]*ncols; isint = [True]*ncols; mn = [None]*ncols
            mx = [None]*ncols; sm = [0]*ncols; ml = [0]*ncols
        else:
            process(rec)

    out = []
    for i in range(ncols):
        h = header[i]
        if cnt[i] == 0:
            out.append(f"{h}: empty")
        elif isint[i]:
            out.append(f"{h}: int count={cnt[i]} min={mn[i]} max={mx[i]} sum={sm[i]}")
        else:
            out.append(f"{h}: text count={cnt[i]} maxlen={ml[i]}")
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))

main()
