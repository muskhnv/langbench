The program parses the input bytes directly with a recursive-descent parser. Each parse function returns the canonical text of its value, so validation and output happen in one pass.

- **Syntax errors.** The parser raises an exception at the first byte that cannot continue any valid JSON text, or at the input length if the text ends early. Number, literal and escape parsing check one byte at a time so the reported offset is exact.
- **Strings.** Runs of plain characters are matched with a regex and decoded as UTF-8. Escapes are handled one by one. A high-surrogate escape is held as pending until the next item:
  - If the next item is a low-surrogate escape, the two form a pair.
  - Anything else (a raw character, another escape, or the closing quote) makes the pending high surrogate unpaired.
  - The smallest backslash offset of any unpaired surrogate is recorded.
- **Duplicate keys.** Each object keeps a set of its decoded keys. A repeated key records its starting offset, and the earliest such offset is reported.
- **Order of checks.** Syntax is checked on the whole input first. Then surrogates, then duplicate keys, and only then is the canonical form printed.
- **Canonical form.**
  - Object members are sorted by decoded key; Python string comparison is code-point order.
  - Numbers are copied verbatim.
  - Strings are re-escaped with a translation table (`\u00xx` uses lowercase hex) and written as UTF-8.
- **Nesting.** Up to 500 nested levels need deep recursion, so the recursion limit is raised.

```python
import sys, re

class PErr(Exception):
    def __init__(self, off):
        self.off = off

def main():
    sys.setrecursionlimit(20000)
    data = sys.stdin.buffer.read()
    n = len(data)
    ws_re = re.compile(rb'[ \t\n]*')
    raw_re = re.compile(rb'[^"\\\x00-\x1f]*')
    dig_re = re.compile(rb'[0-9]*')
    HEX = set(b'0123456789abcdefABCDEF')
    DIG = set(b'0123456789')
    simple = {34: '"', 92: '\\', 47: '/', 98: '\b', 102: '\f', 110: '\n', 114: '\r', 116: '\t'}
    state = {'sur': -1, 'dup': -1, 'dupkey': None}

    def rec_sur(off):
        if state['sur'] < 0 or off < state['sur']:
            state['sur'] = off

    tbl = {}
    for c in range(32):
        tbl[c] = '\\u%04x' % c
    tbl[8] = '\\b'; tbl[12] = '\\f'; tbl[10] = '\\n'; tbl[13] = '\\r'; tbl[9] = '\\t'
    tbl[34] = '\\"'; tbl[92] = '\\\\'

    def canon(s):
        return '"' + s.translate(tbl) + '"'

    def ws(i):
        return ws_re.match(data, i).end()

    def parse_string(i):
        j = i + 1
        parts = []
        pend = -1
        pendval = 0
        while True:
            e = raw_re.match(data, j).end()
            if e > j:
                if pend >= 0:
                    rec_sur(pend); parts.append(chr(pendval)); pend = -1
                parts.append(data[j:e].decode('utf-8'))
                j = e
            if j >= n:
                raise PErr(n)
            c = data[j]
            if c == 34:
                if pend >= 0:
                    rec_sur(pend); parts.append(chr(pendval)); pend = -1
                return ''.join(parts), j + 1
            if c == 92:
                if j + 1 >= n:
                    raise PErr(n)
                d = data[j + 1]
                if d == 117:
                    for k in range(2, 6):
                        if j + k >= n:
                            raise PErr(n)
                        if data[j + k] not in HEX:
                            raise PErr(j + k)
                    v = int(data[j + 2:j + 6], 16)
                    if 0xDC00 <= v <= 0xDFFF and pend >= 0:
                        parts.append(chr(0x10000 + (pendval - 0xD800) * 0x400 + (v - 0xDC00)))
                        pend = -1
                    else:
                        if pend >= 0:
                            rec_sur(pend); parts.append(chr(pendval)); pend = -1
                        if 0xD800 <= v <= 0xDBFF:
                            pend = j; pendval = v
                        elif 0xDC00 <= v <= 0xDFFF:
                            rec_sur(j); parts.append(chr(v))
                        else:
                            parts.append(chr(v))
                    j += 6
                elif d in simple:
                    if pend >= 0:
                        rec_sur(pend); parts.append(chr(pendval)); pend = -1
                    parts.append(simple[d])
                    j += 2
                else:
                    raise PErr(j + 1)
            else:
                raise PErr(j)

    def parse_number(i):
        j = i
        if data[j] == 45:
            j += 1
        if j >= n:
            raise PErr(n)
        c = data[j]
        if c == 48:
            j += 1
        elif 49 <= c <= 57:
            j = dig_re.match(data, j).end()
        else:
            raise PErr(j)
        if j < n and data[j] == 46:
            j += 1
            if j >= n:
                raise PErr(n)
            if data[j] not in DIG:
                raise PErr(j)
            j = dig_re.match(data, j).end()
        if j < n and (data[j] == 101 or data[j] == 69):
            j += 1
            if j < n and (data[j] == 43 or data[j] == 45):
                j += 1
            if j >= n:
                raise PErr(n)
            if data[j] not in DIG:
                raise PErr(j)
            j = dig_re.match(data, j).end()
        return data[i:j].decode('ascii'), j

    def parse_lit(i, lit):
        for k in range(len(lit)):
            if i + k >= n:
                raise PErr(n)
            if data[i + k] != lit[k]:
                raise PErr(i + k)
        return lit.decode(), i + len(lit)

    def parse_value(i):
        if i >= n:
            raise PErr(n)
        c = data[i]
        if c == 123:
            i = ws(i + 1)
            if i < n and data[i] == 125:
                return '{}', i + 1
            members = []
            seen = set()
            while True:
                if i >= n:
                    raise PErr(n)
                if data[i] != 34:
                    raise PErr(i)
                keypos = i
                key, i = parse_string(i)
                i = ws(i)
                if i >= n:
                    raise PErr(n)
                if data[i] != 58:
                    raise PErr(i)
                i = ws(i + 1)
                v, i = parse_value(i)
                i = ws(i)
                if key in seen:
                    if state['dup'] < 0 or keypos < state['dup']:
                        state['dup'] = keypos; state['dupkey'] = key
                else:
                    seen.add(key)
                    members.append((key, v))
                if i >= n:
                    raise PErr(n)
                c2 = data[i]
                if c2 == 44:
                    i = ws(i + 1)
                    continue
                if c2 == 125:
                    i += 1
                    break
                raise PErr(i)
            members.sort(key=lambda t: t[0])
            return '{' + ','.join(canon(k) + ':' + v for k, v in members) + '}', i
        if c == 91:
            i = ws(i + 1)
            if i < n and data[i] == 93:
                return '[]', i + 1
            elems = []
            while True:
                v, i = parse_value(i)
                elems.append(v)
                i = ws(i)
                if i >= n:
                    raise PErr(n)
                c2 = data[i]
                if c2 == 44:
                    i = ws(i + 1)
                    continue
                if c2 == 93:
                    i += 1
                    break
                raise PErr(i)
            return '[' + ','.join(elems) + ']', i
        if c == 34:
            s, i = parse_string(i)
            return canon(s), i
        if c == 45 or 48 <= c <= 57:
            return parse_number(i)
        if c == 116:
            return parse_lit(i, b'true')
        if c == 102:
            return parse_lit(i, b'false')
        if c == 110:
            return parse_lit(i, b'null')
        raise PErr(i)

    out = sys.stdout.buffer
    try:
        i = ws(0)
        val, i = parse_value(i)
        i = ws(i)
        if i != n:
            raise PErr(i)
    except PErr as e:
        out.write(("ERROR %d\n" % e.off).encode())
        return
    if state['sur'] >= 0:
        out.write(("SURROGATE %d\n" % state['sur']).encode())
        return
    if state['dup'] >= 0:
        out.write(("DUPLICATE " + canon(state['dupkey']) + "\n").encode('utf-8'))
        return
    out.write((val + "\n").encode('utf-8'))

main()
```