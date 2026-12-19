This parser reads the input as Latin-1 so that string length equals byte length. It splits fields with regexes, handling quoted fields that contain commas, doubled quotes and newlines. Then it prints each column's statistics as specified.

```python
import sys
import re

def main():
    data_bytes = sys.stdin.buffer.read()
    s = data_bytes.decode('latin-1')
    n = len(s)

    quoted_re = re.compile(r'"([^"]*(?:""[^"]*)*)"')
    unquoted_re = re.compile(r'[^,\n]*')
    int_re = re.compile(r'-?[0-9]+')

    records = []
    if n == 0:
        return

    pos = 0
    rec = []
    while True:
        if pos < n and s[pos] == '"':
            m = quoted_re.match(s, pos)
            if m is None:
                # Malformed; fall back to taking up to next comma/newline
                m2 = unquoted_re.match(s, pos)
                value = m2.group(0)
                pos = m2.end()
            else:
                value = m.group(1).replace('""', '"')
                pos = m.end()
        else:
            m = unquoted_re.match(s, pos)
            value = m.group(0)
            pos = m.end()
        rec.append(value)
        if pos >= n:
            records.append(rec)
            break
        c = s[pos]
        if c == ',':
            pos += 1
            continue
        if c == '\n':
            records.append(rec)
            rec = []
            pos += 1
            if pos >= n:
                break
            continue
        # Unexpected character after a quoted field; skip it defensively
        pos += 1

    if not records:
        return

    header = records[0]
    body = records[1:]
    ncols = len(header)
    out = []
    for i in range(ncols):
        name = header[i]
        vals = []
        for r in body:
            if i < len(r):
                v = r[i]
            else:
                v = ''
            if v:
                vals.append(v)
        if not vals:
            out.append(f"{name}: empty")
            continue
        all_int = True
        for v in vals:
            if not int_re.fullmatch(v):
                all_int = False
                break
        if all_int:
            ints = [int(v) for v in vals]
            out.append(
                f"{name}: int count={len(ints)} min={min(ints)} max={max(ints)} sum={sum(ints)}"
            )
        else:
            maxlen = max(len(v.encode('latin-1')) for v in vals)
            out.append(f"{name}: text count={len(vals)} maxlen={maxlen}")

    sys.stdout.write("\n".join(out) + "\n")

if __name__ == "__main__":
    main()
    sys.exit(0)
```