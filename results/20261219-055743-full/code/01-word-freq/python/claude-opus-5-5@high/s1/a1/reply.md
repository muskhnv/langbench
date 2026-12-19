Read the input as raw bytes. The first line holds `K` and everything after it is the text.

1. Lowercase the text with `bytes.lower()`. This only changes ASCII letters, so other bytes are unaffected.
2. Find words with the regex `[a-z]+`. Each match is a maximal run of letters, and every other byte acts as a separator.
3. Count the words with `Counter`.
4. Sort by count descending, then by word ascending. Comparing the byte strings gives byte order directly.
5. Print the first `K` entries.

If there is no newline after `K`, the text is empty and nothing is printed.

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
    out = [w.decode('ascii') + ' ' + str(n) for w, n in items]
    sys.stdout.write('\n'.join(out) + '\n')

main()
```