```python
import sys
import re


def main():
    data = sys.stdin.read()
    out = []
    acc = {}
    pat = re.compile(r'[0-9]{1,15}(?:\.[0-9]{1,2})?')

    def parse(s):
        # Returns amount in cents if valid and > 0, else None.
        if not pat.fullmatch(s):
            return None
        if '.' in s:
            ip, fp = s.split('.')
            fp = fp.ljust(2, '0')
        else:
            ip, fp = s, '00'
        v = int(ip) * 100 + int(fp)
        return v if v > 0 else None

    for line in data.split('\n'):
        t = line.split()
        if not t:
            continue
        cmd = t[0]
        n = len(t)

        if cmd == 'OPEN' and n == 2:
            name = t[1]
            if name in acc:
                out.append('ERR account exists')
            else:
                acc[name] = 0
                out.append('OK')

        elif cmd == 'DEPOSIT' and n == 3:
            name = t[1]
            amt = parse(t[2])
            if amt is None:
                out.append('ERR invalid amount')
            elif name not in acc:
                out.append('ERR no such account')
            else:
                acc[name] += amt
                out.append('OK')

        elif cmd == 'WITHDRAW' and n == 3:
            name = t[1]
            amt = parse(t[2])
            if amt is None:
                out.append('ERR invalid amount')
            elif name not in acc:
                out.append('ERR no such account')
            elif amt > acc[name]:
                out.append('ERR insufficient funds')
            else:
                acc[name] -= amt
                out.append('OK')

        elif cmd == 'TRANSFER' and n == 4:
            src = t[1]
            dst = t[2]
            amt = parse(t[3])
            if amt is None:
                out.append('ERR invalid amount')
            elif src not in acc or dst not in acc:
                out.append('ERR no such account')
            elif src == dst:
                out.append('ERR same account')
            elif amt > acc[src]:
                out.append('ERR insufficient funds')
            else:
                acc[src] -= amt
                acc[dst] += amt
                out.append('OK')

        else:
            out.append('ERR bad command')

    out.append('BALANCES')
    for name in sorted(acc):
        c = acc[name]
        out.append(f"{name} {c // 100}.{c % 100:02d}")

    sys.stdout.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
    sys.exit(0)
```