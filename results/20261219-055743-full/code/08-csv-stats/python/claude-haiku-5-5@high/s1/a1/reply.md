The program parses the CSV with a character-level state machine, so quoted fields can contain commas, escaped quotes and newlines. It then classifies each column as empty, integer or text and prints the required line. I have not run it; I traced the example by hand and the output matches.

```python
import sys
import re


def parse(s):
    records = []
    n = len(s)
    if n == 0:
        return records
    i = 0
    while True:
        rec = []
        while True:
            if i < n and s[i] == '"':
                i += 1
                buf = []
                while True:
                    j = s.find('"', i)
                    if j == -1:
                        buf.append(s[i:])
                        i = n
                        break
                    buf.append(s[i:j])
                    if j + 1 < n and s[j + 1] == '"':
                        buf.append('"')
                        i = j + 2
                    else:
                        i = j + 1
                        break
                field = ''.join(buf)
            else:
                j = i
                while j < n and s[j] != ',' and s[j] != '\n':
                    j += 1
                field = s[i:j]
                i = j
            rec.append(field)
            if i >= n:
                records.append(rec)
                return records
            c = s[i]
            i += 1
            if c == '\n':
                records.append(rec)
                break
        if i >= n:
            return records


def main():
    data_bytes = sys.stdin.buffer.read()
    s = data_bytes.decode('latin-1')
    records = parse(s)
    if not records:
        return
    header = records[0]
    rows = records[1:]
    int_re = re.compile(r'-?[0-9]+')
    out = []
    ncols = len(header)
    for k in range(ncols):
        name = header[k]
        vals = []
        for r in rows:
            if k < len(r):
                vals.append(r[k])
            else:
                vals.append('')
        nonempty = [v for v in vals if len(v) > 0]
        if not nonempty:
            out.append(f"{name}: empty")
            continue
        is_int = all(int_re.fullmatch(v) is not None for v in nonempty)
        if is_int:
            nums = [int(v) for v in nonempty]
            out.append(
                f"{name}: int count={len(nums)} min={min(nums)} max={max(nums)} sum={sum(nums)}"
            )
        else:
            maxlen = max(len(v) for v in nonempty)
            out.append(f"{name}: text count={len(nonempty)} maxlen={maxlen}")
    text = "\n".join(out) + "\n"
    sys.stdout.buffer.write(text.encode('latin-1'))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
    sys.exit(0)
```