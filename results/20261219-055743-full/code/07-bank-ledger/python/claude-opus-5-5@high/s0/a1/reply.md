Each line is split on whitespace. Blank lines are skipped. Then the six checks run in the stated order, and the first one that fails is reported.

- **Exact money:** amounts are checked with a full-match regex and converted to integer cents, so no floating point is used. A value like `0.00` passes the pattern but is rejected because it is zero.
- **Insufficient funds:** a withdrawal or transfer equal to the balance is allowed.
- **Final output:** balances are printed sorted by name in byte order, as `cents // 100` and `cents % 100` with two digits.

```python
import sys, re

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    amt_re = re.compile(r'[0-9]{1,15}(\.[0-9]{1,2})?')
    acc = {}
    out = []
    ap = out.append

    def parse_amount(s):
        if not amt_re.fullmatch(s):
            return None
        if '.' in s:
            a, b = s.split('.')
            if len(b) == 1:
                b += '0'
            v = int(a) * 100 + int(b)
        else:
            v = int(s) * 100
        if v <= 0:
            return None
        return v

    for line in lines:
        t = line.split()
        if not t:
            continue
        c = t[0]
        n = len(t)
        if c == 'OPEN':
            if n != 2:
                ap('ERR bad command'); continue
            if t[1] in acc:
                ap('ERR account exists'); continue
            acc[t[1]] = 0
            ap('OK')
        elif c == 'DEPOSIT' or c == 'WITHDRAW':
            if n != 3:
                ap('ERR bad command'); continue
            v = parse_amount(t[2])
            if v is None:
                ap('ERR invalid amount'); continue
            name = t[1]
            if name not in acc:
                ap('ERR no such account'); continue
            if c == 'DEPOSIT':
                acc[name] += v
            else:
                if v > acc[name]:
                    ap('ERR insufficient funds'); continue
                acc[name] -= v
            ap('OK')
        elif c == 'TRANSFER':
            if n != 4:
                ap('ERR bad command'); continue
            v = parse_amount(t[3])
            if v is None:
                ap('ERR invalid amount'); continue
            f, to = t[1], t[2]
            if f not in acc or to not in acc:
                ap('ERR no such account'); continue
            if f == to:
                ap('ERR same account'); continue
            if v > acc[f]:
                ap('ERR insufficient funds'); continue
            acc[f] -= v
            acc[to] += v
            ap('OK')
        else:
            ap('ERR bad command')

    ap('BALANCES')
    for name in sorted(acc, key=lambda s: s.encode('latin-1')):
        b = acc[name]
        ap('%s %d.%02d' % (name, b // 100, b % 100))
    sys.stdout.buffer.write(('\n'.join(out) + '\n').encode('latin-1'))

main()
```