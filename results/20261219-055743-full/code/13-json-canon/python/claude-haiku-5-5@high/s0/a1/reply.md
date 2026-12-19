```python
import sys

sys.setrecursionlimit(10000)

class PErr(Exception):
    def __init__(self, pos):
        super().__init__(pos)
        self.pos = pos

b = b""
n = 0
pos = 0
surr_min = None
dup = None

HEXV = {}
for _i, _ch in enumerate("0123456789"):
    HEXV[ord(_ch)] = _i
for _i, _ch in enumerate("abcdef"):
    HEXV[ord(_ch)] = 10 + _i
for _i, _ch in enumerate("ABCDEF"):
    HEXV[ord(_ch)] = 10 + _i

SIMPLE = {
    ord('"'): 0x22,
    ord('\\'): 0x5c,
    ord('/'): 0x2f,
    ord('b'): 8,
    ord('f'): 12,
    ord('n'): 10,
    ord('r'): 13,
    ord('t'): 9,
}


def fail(p):
    raise PErr(p)


def ws():
    global pos
    while pos < n and b[pos] in (32, 9, 10):
        pos += 1


def lit(w):
    global pos
    for ch in w.encode():
        if pos >= n or b[pos] != ch:
            fail(pos)
        pos += 1


def is_digit(c):
    return 0x30 <= c <= 0x39


def parse_number():
    global pos
    start = pos
    if pos < n and b[pos] == 0x2d:
        pos += 1
    if pos < n and b[pos] == 0x30:
        pos += 1
    elif pos < n and 0x31 <= b[pos] <= 0x39:
        pos += 1
        while pos < n and is_digit(b[pos]):
            pos += 1
    else:
        fail(pos)
    if pos < n and b[pos] == 0x2e:
        pos += 1
        if not (pos < n and is_digit(b[pos])):
            fail(pos)
        while pos < n and is_digit(b[pos]):
            pos += 1
    if pos < n and b[pos] in (0x65, 0x45):
        pos += 1
        if pos < n and b[pos] in (0x2b, 0x2d):
            pos += 1
        if not (pos < n and is_digit(b[pos])):
            fail(pos)
        while pos < n and is_digit(b[pos]):
            pos += 1
    return ('num', b[start:pos].decode('ascii'))


def record_unpaired(bs):
    global surr_min
    if surr_min is None or bs < surr_min:
        surr_min = bs


def parse_string():
    global pos
    # b[pos] is '"'
    pos += 1
    items = []
    while True:
        if pos >= n:
            fail(pos)
        c = b[pos]
        if c == 0x22:
            pos += 1
            break
        if c == 0x5c:
            bs = pos
            pos += 1
            if pos >= n:
                fail(pos)
            e = b[pos]
            if e == ord('u'):
                pos += 1
                cp = 0
                for _k in range(4):
                    if pos >= n or pos >= n or b[pos] not in HEXV:
                        fail(pos)
                    cp = cp * 16 + HEXV[b[pos]]
                    pos += 1
                items.append((cp, True, bs))
            elif e in SIMPLE:
                items.append((SIMPLE[e], False, bs))
                pos += 1
            else:
                fail(pos)
        elif c < 0x20:
            fail(pos)
        elif c < 0x80:
            items.append((c, False, -1))
            pos += 1
        else:
            if 0xC0 <= c <= 0xDF:
                L = 2
            elif 0xE0 <= c <= 0xEF:
                L = 3
            else:
                L = 4
            ch = b[pos:pos + L].decode('utf-8')
            items.append((ord(ch), False, -1))
            pos += L
    out = []
    i = 0
    m = len(items)
    while i < m:
        cp, isu, bs = items[i]
        if isu and 0xD800 <= cp <= 0xDBFF:
            if i + 1 < m and items[i + 1][1] and 0xDC00 <= items[i + 1][0] <= 0xDFFF:
                lo = items[i + 1][0]
                out.append(0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00))
                i += 2
                continue
            record_unpaired(bs)
            out.append(cp)
        elif isu and 0xDC00 <= cp <= 0xDFFF:
            record_unpaired(bs)
            out.append(cp)
        else:
            out.append(cp)
        i += 1
    return ''.join(chr(c) for c in out)


def parse_object():
    global pos, dup
    pos += 1
    ws()
    if pos < n and b[pos] == 0x7d:
        pos += 1
        return ('obj', [])
    members = []
    seen = set()
    while True:
        if pos >= n or b[pos] != 0x22:
            fail(pos)
        ks = pos
        key = parse_string()
        if key in seen:
            if dup is None or ks < dup[0]:
                dup = (ks, key)
        seen.add(key)
        ws()
        if pos >= n or b[pos] != 0x3a:
            fail(pos)
        pos += 1
        ws()
        val = parse_value()
        members.append((key, val))
        ws()
        if pos >= n:
            fail(pos)
        if b[pos] == 0x2c:
            pos += 1
            ws()
            continue
        if b[pos] == 0x7d:
            pos += 1
            return ('obj', members)
        fail(pos)


def parse_array():
    global pos
    pos += 1
    ws()
    if pos < n and b[pos] == 0x5d:
        pos += 1
        return ('arr', [])
    elems = []
    while True:
        val = parse_value()
        elems.append(val)
        ws()
        if pos >= n:
            fail(pos)
        if b[pos] == 0x2c:
            pos += 1
            ws()
            continue
        if b[pos] == 0x5d:
            pos += 1
            return ('arr', elems)
        fail(pos)


def parse_value():
    global pos
    if pos >= n:
        fail(pos)
    c = b[pos]
    if c == 0x7b:
        return parse_object()
    if c == 0x5b:
        return parse_array()
    if c == 0x22:
        return ('str', parse_string())
    if c == 0x2d or is_digit(c):
        return parse_number()
    if c == ord('t'):
        lit('true')
        return ('lit', 'true')
    if c == ord('f'):
        lit('false')
        return ('lit', 'false')
    if c == ord('n'):
        lit('null')
        return ('lit', 'null')
    fail(pos)


def esc(s):
    res = []
    for ch in s:
        o = ord(ch)
        if ch == '"':
            res.append('\\"')
        elif ch == '\\':
            res.append('\\\\')
        elif o == 8:
            res.append('\\b')
        elif o == 12:
            res.append('\\f')
        elif o == 10:
            res.append('\\n')
        elif o == 13:
            res.append('\\r')
        elif o == 9:
            res.append('\\t')
        elif o < 0x20:
            res.append('\\u%04x' % o)
        else:
            res.append(ch)
    return ''.join(res)


def canon(v, parts):
    tag = v[0]
    if tag == 'obj':
        members = sorted(v[1], key=lambda m: m[0])
        parts.append('{')
        for idx, (k, val) in enumerate(members):
            if idx:
                parts.append(',')
            parts.append('"' + esc(k) + '":')
            canon(val, parts)
        parts.append('}')
    elif tag == 'arr':
        parts.append('[')
        for idx, val in enumerate(v[1]):
            if idx:
                parts.append(',')
            canon(val, parts)
        parts.append(']')
    elif tag == 'str':
        parts.append('"' + esc(v[1]) + '"')
    else:
        parts.append(v[1])


def main():
    global b, n, pos
    b = sys.stdin.buffer.read()
    n = len(b)
    pos = 0
    try:
        ws()
        v = parse_value()
        ws()
        if pos != n:
            fail(pos)
    except PErr as e:
        sys.stdout.write("ERROR %d\n" % e.pos)
        sys.stdout.flush()
        return 0
    if surr_min is not None:
        sys.stdout.write("SURROGATE %d\n" % surr_min)
        sys.stdout.flush()
        return 0
    if dup is not None:
        line = "DUPLICATE " + '"' + esc(dup[1]) + '"'
        sys.stdout.buffer.write(line.encode('utf-8') + b"\n")
        sys.stdout.flush()
        return 0
    parts = []
    canon(v, parts)
    text = ''.join(parts)
    sys.stdout.buffer.write(text.encode('utf-8') + b"\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    code = main()
    sys.exit(0)
```