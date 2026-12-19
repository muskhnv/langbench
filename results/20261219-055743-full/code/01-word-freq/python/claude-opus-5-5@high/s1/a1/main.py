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
