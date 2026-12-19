The program uses Python's built-in `csv` module, which already follows the rules in the statement:
- Fields are split on `,` and quoted fields may contain commas, newlines and `""` for one quote.
- A trailing `\n` does not create an extra record.

Implementation notes:
- **Large fields:** a single quoted field could be up to 5 MB, so the module's field size limit is raised first.
- **Input reading:** stdin is read as bytes and decoded as Latin-1. For ASCII input, string length then equals byte length, which is what `maxlen` needs.
- **Header only:** the header is the first record. If there are no data records, every column prints `empty`.

For each column:
1. Non-empty values are counted, and the longest value length is tracked.
2. While all non-empty values match `^-?[0-9]+$`, running `min`, `max` and `sum` are kept as Python ints. This also turns `007` into `7` and `-0` into `0`.
3. If no value was non-empty, the column is `empty`. If every non-empty value was an integer, it is `int`; otherwise it is `text`.

```python
import sys, csv, io, re

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    csv.field_size_limit(10**9)
    reader = csv.reader(io.StringIO(data, newline=''))
    rows = iter(reader)
    try:
        header = next(rows)
    except StopIteration:
        return
    ncol = len(header)
    count = [0]*ncol
    maxlen = [0]*ncol
    isint = [True]*ncol
    mn = [None]*ncol
    mx = [None]*ncol
    sm = [0]*ncol
    pat = re.compile(r'-?[0-9]+')
    fm = pat.fullmatch
    for row in rows:
        if not row:
            continue
        for i in range(ncol):
            if i >= len(row):
                break
            v = row[i]
            L = len(v)
            if L == 0:
                continue
            count[i] += 1
            if L > maxlen[i]:
                maxlen[i] = L
            if isint[i]:
                if fm(v):
                    x = int(v)
                    sm[i] += x
                    if mn[i] is None or x < mn[i]:
                        mn[i] = x
                    if mx[i] is None or x > mx[i]:
                        mx[i] = x
                else:
                    isint[i] = False
    out = []
    for i in range(ncol):
        h = header[i]
        if count[i] == 0:
            out.append(f"{h}: empty")
        elif isint[i]:
            out.append(f"{h}: int count={count[i]} min={mn[i]} max={mx[i]} sum={sm[i]}")
        else:
            out.append(f"{h}: text count={count[i]} maxlen={maxlen[i]}")
    sys.stdout.write("\n".join(out) + "\n")

main()
```