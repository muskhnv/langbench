```python
import sys

sys.setrecursionlimit(20000)


class Fail(Exception):
    def __init__(self, idx):
        Exception.__init__(self)
        self.idx = idx


def main():
    data = sys.stdin.buffer.read()
    text = data.decode('utf-8')
    n = len(text)

    boff = [0] * (n + 1)
    off = 0
    for idx, ch in enumerate(text):
        boff[idx] = off
        o = ord(ch)
        if o < 0x80:
            off += 1
        elif o < 0x800:
            off += 2
        elif o < 0x10000:
            off += 3
        else:
            off += 4
    boff[n] = off

    WS = ' \t\n'
    HEX = '0123456789abcdefABCDEF'
    SIMPLE = {'"': '"', '\\': '\\', '/': '/', 'b': '\b', 'f': '\f',
              'n': '\n', 'r': '\r', 't': '\t'}

    # translation table for canonical strings
    table = {}
    for i in range(0x20):
        table[i] = '\\u%04x' % i
    table[0x08] = '\\b'
    table[0x0C] = '\\f'
    table[0x0A] = '\\n'
    table[0x0D] = '\\r'
    table[0x09] = '\\t'
    table[ord('"')] = '\\"'
    table[ord('\\')] = '\\\\'

    def canon_str(s):
        return '"' + s.translate(table) + '"'

    def isdig(c):
        return '0' <= c <= '9'

    sur = [None]   # min char index of backslash of an unpaired surrogate escape
    dup = [None]   # (char index of second occurrence, key)

    def skip(i):
        while i < n and text[i] in WS:
            i += 1
        return i

    def pstr(i):
        # text[i] == '"'
        j = i + 1
        items = []
        while True:
            if j >= n:
                raise Fail(n)
            c = text[j]
            if c == '"':
                j += 1
                break
            o = ord(c)
            if o < 0x20:
                raise Fail(j)
            if c == '\\':
                bs = j
                j += 1
                if j >= n:
                    raise Fail(n)
                e = text[j]
                if e in SIMPLE:
                    items.append((ord(SIMPLE[e]), None))
                    j += 1
                elif e == 'u':
                    v = 0
                    for k in range(1, 5):
                        idx = j + k
                        if idx >= n:
                            raise Fail(n)
                        h = text[idx]
                        if h in HEX:
                            v = v * 16 + int(h, 16)
                        else:
                            raise Fail(idx)
                    items.append((v, bs))
                    j += 5
                else:
                    raise Fail(j)
            else:
                items.append((o, None))
                j += 1
        res = []
        k = 0
        L = len(items)
        while k < L:
            v, bs = items[k]
            if 0xD800 <= v <= 0xDBFF:
                if k + 1 < L and 0xDC00 <= items[k + 1][0] <= 0xDFFF:
                    lo = items[k + 1][0]
                    res.append(chr(0x10000 + (v - 0xD800) * 0x400 + (lo - 0xDC00)))
                    k += 2
                    continue
                if bs is not None:
                    if sur[0] is None or bs < sur[0]:
                        sur[0] = bs
                res.append(chr(v))
                k += 1
            elif 0xDC00 <= v <= 0xDFFF:
                if bs is not None:
                    if sur[0] is None or bs < sur[0]:
                        sur[0] = bs
                res.append(chr(v))
                k += 1
            else:
                res.append(chr(v))
                k += 1
        return ''.join(res), j

    def pnum(i):
        j = i
        if text[j] == '-':
            j += 1
        if j >= n or not isdig(text[j]):
            raise Fail(j)
        if text[j] == '0':
            j += 1
        else:
            while j < n and isdig(text[j]):
                j += 1
        if j < n and text[j] == '.':
            j += 1
            if j >= n or not isdig(text[j]):
                raise Fail(j)
            while j < n and isdig(text[j]):
                j += 1
        if j < n and text[j] in 'eE':
            j += 1
            if j < n and text[j] in '+-':
                j += 1
            if j >= n or not isdig(text[j]):
                raise Fail(j)
            while j < n and isdig(text[j]):
                j += 1
        return text[i:j], j

    def plit(i, word):
        for k in range(len(word)):
            j = i + k
            if j >= n or text[j] != word[k]:
                raise Fail(j)
        return word, i + len(word)

    def pobj(i):
        i = skip(i + 1)
        if i < n and text[i] == '}':
            return '{}', i + 1
        members = []
        seen = set()
        while True:
            if i >= n or text[i] != '"':
                raise Fail(i)
            kstart = i
            key, i = pstr(i)
            i = skip(i)
            if i >= n or text[i] != ':':
                raise Fail(i)
            i = skip(i + 1)
            val, i = pv(i)
            i = skip(i)
            if key in seen:
                if dup[0] is None or kstart < dup[0][0]:
                    dup[0] = (kstart, key)
            else:
                seen.add(key)
            members.append((key, val))
            if i < n and text[i] == ',':
                i = skip(i + 1)
                continue
            elif i < n and text[i] == '}':
                i += 1
                break
            else:
                raise Fail(i)
        members.sort(key=lambda m: m[0])
        out = '{' + ','.join(canon_str(k) + ':' + v for k, v in members) + '}'
        return out, i

    def parr(i):
        i = skip(i + 1)
        if i < n and text[i] == ']':
            return '[]', i + 1
        elems = []
        while True:
            val, i = pv(i)
            elems.append(val)
            i = skip(i)
            if i < n and text[i] == ',':
                i = skip(i + 1)
                continue
            elif i < n and text[i] == ']':
                i += 1
                break
            else:
                raise Fail(i)
        return '[' + ','.join(elems) + ']', i

    def pv(i):
        if i >= n:
            raise Fail(i)
        c = text[i]
        if c == '{':
            return pobj(i)
        if c == '[':
            return parr(i)
        if c == '"':
            s, j = pstr(i)
            return canon_str(s), j
        if c == '-' or isdig(c):
            return pnum(i)
        if c == 't':
            return plit(i, 'true')
        if c == 'f':
            return plit(i, 'false')
        if c == 'n':
            return plit(i, 'null')
        raise Fail(i)

    try:
        i = skip(0)
        val, i = pv(i)
        i = skip(i)
        if i < n:
            raise Fail(i)
    except Fail as e:
        line = 'ERROR %d' % boff[e.idx]
        sys.stdout.buffer.write((line + '\n').encode('utf-8'))
        sys.exit(0)

    if sur[0] is not None:
        line = 'SURROGATE %d' % boff[sur[0]]
    elif dup[0] is not None:
        line = 'DUPLICATE ' + canon_str(dup[0][1])
    else:
        line = val
    sys.stdout.buffer.write((line + '\n').encode('utf-8'))
    sys.exit(0)


main()
```