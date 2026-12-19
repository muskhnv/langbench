```python
import sys
import re
from collections import Counter


def main():
    data = sys.stdin.buffer.read()
    nl = data.find(b'\n')
    if nl == -1:
        first = data
        text = b''
    else:
        first = data[:nl]
        text = data[nl + 1:]
    try:
        k = int(first.strip())
    except ValueError:
        k = 0

    words = re.findall(rb'[A-Za-z]+', text)
    counts = Counter(w.lower() for w in words)

    items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    out_lines = []
    for w, c in items[:max(k, 0)]:
        out_lines.append(w.decode('ascii') + ' ' + str(c))

    if out_lines:
        sys.stdout.write('\n'.join(out_lines) + '\n')


if __name__ == '__main__':
    main()
    sys.exit(0)
```