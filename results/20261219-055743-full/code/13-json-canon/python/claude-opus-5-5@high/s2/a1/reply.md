The program reads standard input as raw bytes, so every offset it reports is a byte offset. It parses the JSON with a single left-to-right recursive-descent pass.

**Syntax errors.** JSON can be parsed with one byte of lookahead, so the first byte the parser rejects is exactly where the longest valid prefix ends. If the input runs out first, the reported offset is the input length.
- Bytes of 0x80 or above are accepted only inside strings. The input is valid UTF-8, so any non-ASCII byte outside a string (a BOM, for instance) is rejected at its first byte.
- Inside a string, a raw control character, a bad escape letter or a non-hex digit in `\u` is reported at its own offset.
- A number is read greedily. Whatever comes after it, such as the `1` in `01`, is then rejected by the caller.

**Surrogates.** After a high-surrogate `\u` escape, the parser checks whether the next six bytes form a low-surrogate escape. If they do, the two are combined into one character. Otherwise the escape is unpaired. The offset of the first unpaired backslash is remembered. If the following bytes are malformed, the main loop raises the syntax error at the right place.

**Duplicates.** Each object keeps a set of its decoded keys. The first repeat found while parsing left to right is the earliest second occurrence in the input, because a nested object's members appear in the input before the outer members that follow it.

**Canonical output.** Strings are re-escaped with a translation table. Objects are sorted on Python `str` values, which compare by code point. Numbers are copied as raw bytes.

**Order of checks.** The result is printed in the required priority: syntax error, then surrogate, then duplicate, then the canonical form.

```python
import sys, re

def main():
    data = sys.stdin.buffer.read()
    n = len(data)
    sys.setrecursionlimit(20000)

    class Err(Exception):
        pass

    state = {'sur': None, 'dup': None}
    plain = re.compile(rb'[^"\\\x00-\x1f]+')
    table = {k: '\\u%04x' % k for k in range(32)}
    table[8] = '\\b'; table[12] = '\\f'; table[10] = '\\n'; table[13] = '\\r'; table[9] = '\\t'
    table[34] = '\\"'; table[92] = '\\\\'
    simple = {34: '"', 92: '\\', 47: '/', 98: '\b', 102: '\f', 110: '\n', 114: '\r', 116: '\t'}
    HEX = b'0123456789abcdefABCDEF'

    def err(i):
        raise Err(min(i, n))

    def ws(i):
        while i < n and data[i] in (32, 9, 10):
            i += 1
        return i

    def canon(s):
        return '"' + s.translate(table) + '"'

    def read_hex(j):
        # returns value or raises at first bad position
        v = 0
        for k in range(j, j + 4):
            if k >= n:
                err(n)
            c = data[k]
            if c not in HEX:
                err(k)
            v = v * 16 + int(chr(c), 16)
        return v

    def try_hex(j):
        if j + 4 > n:
            return None
        s = data[j:j + 4]
        for c in s:
            if c not in HEX:
                return None
        return int(s.decode(), 16)

    def parse_string(i):
        i += 1
        parts = []
        while True:
            m = plain.match(data, i)
            if m:
                parts.append(data[i:m.end()].decode('utf-8'))
                i = m.end()
            if i >= n:
                err(n)
            c = data[i]
            if c == 34:
                return ''.join(parts), i + 1
            if c == 92:
                if i + 1 >= n:
                    err(n)
                e = data[i + 1]
                if e in simple:
                    parts.append(simple[e])
                    i += 2
                elif e == 117:
                    v = read_hex(i + 2)
                    if 0xD800 <= v <= 0xDBFF:
                        j = i + 6
                        paired = False
                        if j + 1 < n and data[j] == 92 and data[j + 1] == 117:
                            w = try_hex(j + 2)
                            if w is not None and 0xDC00 <= w <= 0xDFFF:
                                parts.append(chr(0x10000 + (v - 0xD800) * 0x400 + (w - 0xDC00)))
                                i = j + 6
                                paired = True
                        if not paired:
                            if state['sur'] is None:
                                state['sur'] = i
                            parts.append(chr(v))
                            i += 6
                    elif 0xDC00 <= v <= 0xDFFF:
                        if state['sur'] is None:
                            state['sur'] = i
                        parts.append(chr(v))
                        i += 6
                    else:
                        parts.append(chr(v))
                        i += 6
                else:
                    err(i + 1)
            else:
                err(i)

    def is_digit(i):
        return i < n and 48 <= data[i] <= 57

    def parse_number(i):
        st = i
        if data[i] == 45:
            i += 1
        if i >= n:
            err(n)
        if data[i] == 48:
            i += 1
        elif 49 <= data[i] <= 57:
            i += 1
            while is_digit(i):
                i += 1
        else:
            err(i)
        if i < n and data[i] == 46:
            i += 1
            if not is_digit(i):
                err(i)
            while is_digit(i):
                i += 1
        if i < n and data[i] in (101, 69):
            i += 1
            if i < n and data[i] in (43, 45):
                i += 1
            if not is_digit(i):
                err(i)
            while is_digit(i):
                i += 1
        return data[st:i].decode(), i

    def parse_value(i):
        if i >= n:
            err(n)
        c = data[i]
        if c == 123:
            i = ws(i + 1)
            if i < n and data[i] == 125:
                return '{}', i + 1
            members = []
            keys = set()
            while True:
                if i >= n:
                    err(n)
                if data[i] != 34:
                    err(i)
                k, i = parse_string(i)
                if k in keys:
                    if state['dup'] is None:
                        state['dup'] = canon(k)
                else:
                    keys.add(k)
                i = ws(i)
                if i >= n:
                    err(n)
                if data[i] != 58:
                    err(i)
                i = ws(i + 1)
                v, i = parse_value(i)
                members.append((k, v))
                i = ws(i)
                if i >= n:
                    err(n)
                if data[i] == 44:
                    i = ws(i + 1)
                    continue
                if data[i] == 125:
                    i += 1
                    break
                err(i)
            members.sort(key=lambda x: x[0])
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
                    err(n)
                if data[i] == 44:
                    i = ws(i + 1)
                    continue
                if data[i] == 93:
                    i += 1
                    break
                err(i)
            return '[' + ','.join(elems) + ']', i
        if c == 34:
            s, i = parse_string(i)
            return canon(s), i
        if c == 45 or 48 <= c <= 57:
            return parse_number(i)
        for kw in (b'true', b'false', b'null'):
            if c == kw[0]:
                for k in range(len(kw)):
                    if i + k >= n:
                        err(n)
                    if data[i + k] != kw[k]:
                        err(i + k)
                return kw.decode(), i + len(kw)
        err(i)

    try:
        i = ws(0)
        val, i = parse_value(i)
        i = ws(i)
        if i != n:
            err(i)
    except Err as e:
        sys.stdout.write('ERROR %d\n' % e.args[0])
        return
    if state['sur'] is not None:
        sys.stdout.write('SURROGATE %d\n' % state['sur'])
        return
    if state['dup'] is not None:
        sys.stdout.buffer.write(('DUPLICATE ' + state['dup'] + '\n').encode('utf-8'))
        return
    sys.stdout.buffer.write((val + '\n').encode('utf-8'))

main()
```