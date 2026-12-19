```python
import re
import sys


def main():
    raw = sys.stdin.buffer.read()
    data = raw.decode('utf-8', 'surrogateescape')
    n = len(data)
    sep = re.compile(r'[,\n]')
    int_re = re.compile(r'-?[0-9]+')

    def parse_quoted(pos):
        # data[pos] == '"'
        i = pos + 1
        parts = []
        while True:
            j = data.find('"', i)
            if j == -1:
                # Malformed: take rest of input
                parts.append(data[i:])
                end = n
                break
            parts.append(data[i:j])
            if j + 1 < n and data[j + 1] == '"':
                parts.append('"')
                i = j + 2
            else:
                end = j + 1
                break
        return ''.join(parts), end

    records = []
    row = []
    pos = 0
    while True:
        if pos < n and data[pos] == '"':
            val, pos = parse_quoted(pos)
        else:
            m = sep.search(data, pos)
            end = m.start() if m else n
            val = data[pos:end]
            pos = end
        row.append(val)
        if pos >= n:
            records.append(row)
            break
        c = data[pos]
        pos += 1
        if c == '\n':
            records.append(row)
            row = []
            if pos >= n:
                break
        # else c == ',' : continue with next field

    if not records:
        return

    header = records[0]
    body = records[1:]
    ncol = len(header)
    out = []
    for i in range(ncol):
        name = header[i]
        values = [r[i] for r in body if i < len(r)]
        nonempty = [v for v in values if v != '']
        if not nonempty:
            out.append(f"{name}: empty")
            continue
        if all(int_re.fullmatch(v) for v in nonempty):
            ints = [int(v) for v in nonempty]
            out.append(
                f"{name}: int count={len(ints)} min={min(ints)} "
                f"max={max(ints)} sum={sum(ints)}"
            )
        else:
            maxlen = max(len(v.encode('utf-8', 'surrogateescape')) for v in nonempty)
            out.append(f"{name}: text count={len(nonempty)} maxlen={maxlen}")

    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
```