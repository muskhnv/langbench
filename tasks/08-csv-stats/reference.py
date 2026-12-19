import re
import sys

INT = re.compile(r"-?[0-9]+")


def parse(data: str) -> list[list[str]]:
    records: list[list[str]] = []
    rec: list[str] = []
    i, n = 0, len(data)
    while i < n:
        # start of a field
        if data[i] == '"':
            i += 1
            buf = []
            while True:
                if data[i] == '"':
                    if i + 1 < n and data[i + 1] == '"':
                        buf.append('"')
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    buf.append(data[i])
                    i += 1
            value = "".join(buf)
        else:
            j = i
            while j < n and data[j] not in ",\n":
                j += 1
            value = data[i:j]
            i = j
        rec.append(value)
        if i >= n:
            break
        if data[i] == ",":
            i += 1
            if i == n:  # trailing comma at EOF: one more empty field
                rec.append("")
            continue
        # newline: end of record
        records.append(rec)
        rec = []
        i += 1
    if rec:
        records.append(rec)
    return records


def solve(data: str) -> str:
    records = parse(data)
    header, rows = records[0], records[1:]
    out = []
    for c, name in enumerate(header):
        vals = [row[c] for row in rows if row[c] != ""]
        if not vals:
            out.append(f"{name}: empty")
        elif all(INT.fullmatch(v) for v in vals):
            nums = [int(v) for v in vals]
            out.append(f"{name}: int count={len(nums)} min={min(nums)} max={max(nums)} sum={sum(nums)}")
        else:
            out.append(f"{name}: text count={len(vals)} maxlen={max(len(v) for v in vals)}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
