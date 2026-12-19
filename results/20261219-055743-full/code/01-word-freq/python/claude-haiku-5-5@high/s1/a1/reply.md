The program reads all of stdin as bytes, splits off the first line to get `K`, and lowercases the rest (bytes `.lower()` only affects ASCII). It then extracts maximal runs of `[a-z]`, counts them, and sorts by count descending and word ascending before printing the top `K`. Working in bytes keeps the ASCII-only word definition exact, and the output is written as bytes to avoid any encoding issues.

```python
import sys
import re
from collections import Counter


def main():
    data = sys.stdin.buffer.read()
    parts = data.split(b'\n', 1)
    first = parts[0].strip()
    try:
        k = int(first)
    except ValueError:
        k = 0
    text = parts[1] if len(parts) > 1 else b''
    text = text.lower()
    words = re.findall(rb'[a-z]+', text)
    counts = Counter(words)
    items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    out = []
    for w, c in items[:k]:
        out.append(w + b' ' + str(c).encode('ascii'))
    if out:
        sys.stdout.buffer.write(b'\n'.join(out) + b'\n')
    sys.stdout.flush()


if __name__ == '__main__':
    main()
    sys.exit(0)
```