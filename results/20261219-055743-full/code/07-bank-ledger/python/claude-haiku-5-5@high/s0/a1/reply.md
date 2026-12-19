```python
import sys
import re


def main():
    data = sys.stdin.read()
    lines = data.split('\n')

    accounts = {}
    out = []

    amount_pat = re.compile(r'[0-9]{1,15}(\.[0-9]{1,2})?')
    splitter = re.compile(r'[ \t]+')

    def parse_amount(s):
        # Returns amount in cents (positive int) or None if invalid.
        if amount_pat.fullmatch(s) is None:
            return None
        if '.' in s:
            ip, fp = s.split('.')
            fp = fp + '0' * (2 - len(fp))
        else:
            ip, fp = s, '00'
        cents = int(ip) * 100 + int(fp)
        if cents <= 0:
            return None
        return cents

    def fmt(c):
        return "%d.%02d" % (c // 100, c % 100)

    for raw in lines:
        line = raw.rstrip('\r')
        toks = [t for t in splitter.split(line) if t]
        if not toks:
            continue
        cmd = toks[0]
        n = len(toks)

        if cmd == 'OPEN' and n == 2:
            name = toks[1]
            if name in accounts:
                out.append('ERR account exists')
            else:
                accounts[name] = 0
                out.append('OK')

        elif cmd == 'DEPOSIT' and n == 3:
            name = toks[1]
            amt = parse_amount(toks[2])
            if amt is None:
                out.append('ERR invalid amount')
            elif name not in accounts:
                out.append('ERR no such account')
            else:
                accounts[name] += amt
                out.append('OK')

        elif cmd == 'WITHDRAW' and n == 3:
            name = toks[1]
            amt = parse_amount(toks[2])
            if amt is None:
                out.append('ERR invalid amount')
            elif name not in accounts:
                out.append('ERR no such account')
            elif accounts[name] < amt:
                out.append('ERR insufficient funds')
            else:
                accounts[name] -= amt
                out.append('OK')

        elif cmd == 'TRANSFER' and n == 4:
            src = toks[1]
            dst = toks[2]
            amt = parse_amount(toks[3])
            if amt is None:
                out.append('ERR invalid amount')
            elif src not in accounts or dst not in accounts:
                out.append('ERR no such account')
            elif src == dst:
                out.append('ERR same account')
            elif accounts[src] < amt:
                out.append('ERR insufficient funds')
            else:
                accounts[src] -= amt
                accounts[dst] += amt
                out.append('OK')

        else:
            out.append('ERR bad command')

    out.append('BALANCES')
    for name in sorted(accounts):
        out.append(name + ' ' + fmt(accounts[name]))

    sys.stdout.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
    sys.exit(0)
```