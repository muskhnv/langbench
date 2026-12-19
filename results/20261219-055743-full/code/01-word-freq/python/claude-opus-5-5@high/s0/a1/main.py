import sys, re, heapq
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
    c = Counter(words)
    top = heapq.nsmallest(k, c.items(), key=lambda x: (-x[1], x[0]))
    out = [w.decode() + ' ' + str(n) for w, n in top]
    if out:
        sys.stdout.write('\n'.join(out) + '\n')

main()
