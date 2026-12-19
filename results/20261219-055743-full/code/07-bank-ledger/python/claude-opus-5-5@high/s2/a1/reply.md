The program reads each line, splits it on spaces and tabs, and runs the six checks in the order the task gives.

- **Line handling:** The trailing line ending is removed. A line that holds only whitespace is skipped. Every other line is split on runs of spaces and tabs.
- **Command check:** Each command has a fixed token count: 2 for `OPEN`, 3 for `DEPOSIT`/`WITHDRAW`, 4 for `TRANSFER`. An unknown command or a wrong token count gives `ERR bad command`.
- **Amounts:** An amount must fully match `[0-9]{1,15}(\.[0-9]{1,2})?`. The full-match form avoids `$` also matching just before a trailing newline. A valid amount becomes an integer number of cents, so no floating point is used. An amount of zero cents is rejected as `ERR invalid amount`.
- **Order of checks:**
  - `OPEN` of an existing name gives `ERR account exists`.
  - Next the amount is validated.
  - Next both accounts must exist. For `TRANSFER`, `<from>` is checked before `<to>`.
  - Next a transfer to the same account is rejected.
  - Last, the balance must cover the withdrawal or transfer.
- **Output:** Balances are printed in byte order of the names, as `cents // 100` and `cents % 100` with two digits. Input is decoded as Latin-1 so byte order is kept.

```python
import sys, re

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    amt_re = re.compile(r'([0-9]{1,15})(?:\.([0-9]{1,2}))?\Z')
    splitter = re.compile(r'[ \t]+')
    acc = {}
    out = []
    counts = {'OPEN': 2, 'DEPOSIT': 3, 'WITHDRAW': 3, 'TRANSFER': 4}

    def parse_amt(s):
        m = amt_re.match(s)
        if not m:
            return None
        ip = int(m.group(1))
        fp = m.group(2)
        if fp is None:
            c = 0
        elif len(fp) == 1:
            c = int(fp) * 10
        else:
            c = int(fp)
        v = ip * 100 + c
        if v <= 0:
            return None
        return v

    for line in lines:
        if line.endswith('\r'):
            line = line[:-1]
        if line.strip() == '':
            continue
        s = line.strip(' \t')
        toks = splitter.split(s) if s else []
        if not toks:
            # whitespace like \r\v only, but strip() didn't consider it blank? fallback
            out.append("ERR bad command")
            continue
        cmd = toks[0]
        if cmd not in counts or len(toks) != counts[cmd]:
            out.append("ERR bad command")
            continue
        if cmd == 'OPEN':
            n = toks[1]
            if n in acc:
                out.append("ERR account exists")
            else:
                acc[n] = 0
                out.append("OK")
            continue
        a = parse_amt(toks[-1])
        if a is None:
            out.append("ERR invalid amount")
            continue
        if cmd == 'DEPOSIT':
            n = toks[1]
            if n not in acc:
                out.append("ERR no such account")
                continue
            acc[n] += a
            out.append("OK")
        elif cmd == 'WITHDRAW':
            n = toks[1]
            if n not in acc:
                out.append("ERR no such account")
                continue
            if a > acc[n]:
                out.append("ERR insufficient funds")
                continue
            acc[n] -= a
            out.append("OK")
        else:
            f = toks[1]; t = toks[2]
            if f not in acc or t not in acc:
                out.append("ERR no such account")
                continue
            if f == t:
                out.append("ERR same account")
                continue
            if a > acc[f]:
                out.append("ERR insufficient funds")
                continue
            acc[f] -= a
            acc[t] += a
            out.append("OK")
    out.append("BALANCES")
    for n in sorted(acc, key=lambda x: x.encode('latin-1')):
        v = acc[n]
        out.append("%s %d.%02d" % (n, v // 100, v % 100))
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode('latin-1'))

main()
```