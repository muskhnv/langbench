```python
import sys
import re


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    accounts = {}
    out = []
    amt_re = re.compile(r'[0-9]{1,15}(?:\.[0-9]{1,2})?')
    splitter = re.compile(r'[ \t]+')

    def parse_amount(s):
        if not amt_re.fullmatch(s):
            return None
        if '.' in s:
            ip, fp = s.split('.', 1)
            fp = fp.ljust(2, '0')
        else:
            ip, fp = s, '00'
        c = int(ip) * 100 + int(fp)
        return c if c > 0 else None

    for raw in data.split('\n'):
        line = raw.rstrip('\r')
        tokens = [t for t in splitter.split(line) if t]
        if not tokens:
            continue
        cmd = tokens[0]
        n = len(tokens)

        if cmd == 'OPEN' and n == 2:
            name = tokens[1]
            if name in accounts:
                out.append("ERR account exists")
            else:
                accounts[name] = 0
                out.append("OK")

        elif cmd == 'DEPOSIT' and n == 3:
            name = tokens[1]
            amt = parse_amount(tokens[2])
            if amt is None:
                out.append("ERR invalid amount")
            elif name not in accounts:
                out.append("ERR no such account")
            else:
                accounts[name] += amt
                out.append("OK")

        elif cmd == 'WITHDRAW' and n == 3:
            name = tokens[1]
            amt = parse_amount(tokens[2])
            if amt is None:
                out.append("ERR invalid amount")
            elif name not in accounts:
                out.append("ERR no such account")
            elif amt > accounts[name]:
                out.append("ERR insufficient funds")
            else:
                accounts[name] -= amt
                out.append("OK")

        elif cmd == 'TRANSFER' and n == 4:
            src = tokens[1]
            dst = tokens[2]
            amt = parse_amount(tokens[3])
            if amt is None:
                out.append("ERR invalid amount")
            elif src not in accounts or dst not in accounts:
                out.append("ERR no such account")
            elif src == dst:
                out.append("ERR same account")
            elif amt > accounts[src]:
                out.append("ERR insufficient funds")
            else:
                accounts[src] -= amt
                accounts[dst] += amt
                out.append("OK")

        else:
            out.append("ERR bad command")

    out.append("BALANCES")
    for name in sorted(accounts.keys()):
        c = accounts[name]
        out.append("%s %d.%02d" % (name, c // 100, c % 100))

    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
```