Approach:
- Read stdin as bytes and split off the first line, which holds `K`.
- Lowercase the remaining text and extract words with the byte regex `[a-z]+`.
- Count occurrences with `Counter`.
- Sort by count descending, then by word ascending. Since the words are lowercase ASCII bytes, comparing them gives byte order.
- Print the first `K` entries.

Edge cases: if there is no newline, the whole input is the first line and the text is empty, so nothing is printed. `int()` accepts a bytes value with surrounding whitespace, so a trailing `\r` on the first line is fine.

Performance: `findall` on 4 MB with `Counter` is fast enough. The sort covers only the distinct words, so it is cheap; `heapq.nsmallest` would also work.

```python
import sys, re
from collections import Counter

def main():
    data = sys.stdin.buffer.read()
    nl = data.find(b'\n')
    if nl == -1:
        first = data
        text = b''
    else:
        first = data[:nl]
        text = data[nl+1:]
    first = first.strip()
    if not first:
        return
    k = int(first)
    words = re.findall(rb'[a-z]+', text.lower())
    if not words:
        return
    c = Counter(words)
    items = sorted(c.items(), key=lambda x: (-x[1], x[0]))[:k]
    out = [w.decode() + ' ' + str(n) for w, n in items]
    sys.stdout.write('\n'.join(out) + '\n')

main()
```