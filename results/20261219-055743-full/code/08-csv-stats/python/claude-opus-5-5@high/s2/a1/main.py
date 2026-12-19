import sys, re

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    pat = re.compile(r'(?:"([^"]*(?:""[^"]*)*)"|([^,\n"]*))(,|\n|$)')
    intre = re.compile(r'-?[0-9]+')
    n = len(data)
    pos = 0
    records = []
    rec = []
    if n == 0:
        return
    match = pat.match
    while True:
        m = match(data, pos)
        if m is None:
            break
        q = m.group(1)
        if q is not None:
            v = q.replace('""', '"') if '"' in q else q
        else:
            v = m.group(2)
        rec.append(v)
        sep = m.group(3)
        pos = m.end()
        if sep == ',':
            continue
        records.append(rec)
        rec = []
        if sep == '' or pos >= n:
            break
    if not records:
        return
    header = records[0]
    ncol = len(header)
    out = []
    rows = records[1:]
    for c in range(ncol):
        count = 0
        maxlen = 0
        isint = True
        mn = None
        mx = None
        s = 0
        for r in rows:
            v = r[c] if c < len(r) else ''
            L = len(v)
            if L == 0:
                continue
            count += 1
            if L > maxlen:
                maxlen = L
            if isint:
                if intre.fullmatch(v):
                    x = int(v)
                    s += x
                    if mn is None or x < mn:
                        mn = x
                    if mx is None or x > mx:
                        mx = x
                else:
                    isint = False
        h = header[c]
        if count == 0:
            out.append(f"{h}: empty")
        elif isint:
            out.append(f"{h}: int count={count} min={mn} max={mx} sum={s}")
        else:
            out.append(f"{h}: text count={count} maxlen={maxlen}")
    sys.stdout.write("\n".join(out) + "\n")

main()
