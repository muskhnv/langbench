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
