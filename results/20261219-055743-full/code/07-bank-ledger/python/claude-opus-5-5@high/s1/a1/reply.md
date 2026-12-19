Integer cents keep the arithmetic exact, and the checks run in the order the task specifies. Names are kept as bytes, so sorting gives byte order.

- **Reading lines:** input is read as bytes and split on `\n`, with a trailing `\r` stripped.
- **Tokens:** split on runs of spaces or tabs only. A line that is empty or only whitespace is skipped.
- **Command shape:** the command name and token count must match exactly (`OPEN` 2, `DEPOSIT`/`WITHDRAW` 3, `TRANSFER` 4). Otherwise the result is `ERR bad command`.
- **Amounts:** an amount must fully match `[0-9]{1,15}(\.[0-9]{1,2})?`. It is then converted to integer cents and must be greater than zero.
- **Balances:** printed as `cents // 100` and `cents % 100`, with the remainder zero-padded to two digits.

```python
import sys, re

AMT = re.compile(rb'([0-9]{1,15})(?:\.([0-9]{1,2}))?')
SPLIT = re.compile(rb'[ \t]+')

def parse_amount(s):
    m = AMT.fullmatch(s)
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

def main():
    data = sys.stdin.buffer.read()
    lines = data.split(b'\n')
    acc = {}
    out = []
    counts = {b'OPEN': 2, b'DEPOSIT': 3, b'WITHDRAW': 3, b'TRANSFER': 4}
    for line in lines:
        if line.endswith(b'\r'):
            line = line[:-1]
        if not line.strip():
            continue
        toks = [t for t in SPLIT.split(line) if t]
        if not toks:
            continue
        cmd = toks[0]
        if cmd not in counts or len(toks) != counts[cmd]:
            out.append("ERR bad command")
            continue
        if cmd == b'OPEN':
            n = toks[1]
            if n in acc:
                out.append("ERR account exists")
            else:
                acc[n] = 0
                out.append("OK")
            continue
        if cmd == b'TRANSFER':
            a = parse_amount(toks[3])
            if a is None:
                out.append("ERR invalid amount")
                continue
            f, t = toks[1], toks[2]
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
            continue
        a = parse_amount(toks[2])
        if a is None:
            out.append("ERR invalid amount")
            continue
        n = toks[1]
        if n not in acc:
            out.append("ERR no such account")
            continue
        if cmd == b'DEPOSIT':
            acc[n] += a
            out.append("OK")
        else:
            if a > acc[n]:
                out.append("ERR insufficient funds")
                continue
            acc[n] -= a
            out.append("OK")
    out.append("BALANCES")
    for n in sorted(acc):
        v = acc[n]
        out.append("%s %d.%02d" % (n.decode('latin-1'), v // 100, v % 100))
    sys.stdout.write("\n".join(out) + "\n")

main()
```