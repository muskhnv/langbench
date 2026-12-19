import sys
import re
from collections import Counter


def main():
    data = sys.stdin.buffer.read()
    parts = data.split(b'\n', 1)
    k = int(parts[0].strip())
    text = parts[1] if len(parts) > 1 else b''
    words = re.findall(rb'[A-Za-z]+', text)
    cnt = Counter(w.lower() for w in words)
    items = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    out = [f"{w.decode('ascii')} {c}" for w, c in items]
    if out:
        sys.stdout.write("\n".join(out) + "\n")
    sys.exit(0)


main()
