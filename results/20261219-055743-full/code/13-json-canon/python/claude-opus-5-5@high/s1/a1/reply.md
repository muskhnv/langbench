The program is a byte-level recursive-descent parser. The grammar is LL(1), so the first byte the parser cannot accept is exactly the error offset the task asks for. If the input ends before the text is complete, the offset is the input length.

- **Syntax errors** are raised as an exception carrying that offset. They take priority because the whole input is parsed before any other check is reported.
- **Surrogates:** each string is kept as a list of raw chunks and `\u` escapes. After the string closes, escapes are paired left to right. Only a high escape directly followed by a low escape forms a pair. Every other surrogate escape is unpaired, and the backslash offset of the first one in the input is recorded.
- **Duplicate keys** are checked per object at the moment each key is parsed. Keys are read in input order, so the first duplicate recorded is the one whose second occurrence starts earliest.
- **Canonical output:** values are serialized as they are parsed. Object members are sorted by decoded key, and Python string comparison is already code-point order. Numbers are copied verbatim, and strings are re-escaped with a translation table.

```python
import sys, re

def main():
    sys.setrecursionlimit(20000)
    data = sys.stdin.buffer.read()
    n = len(data)
    WS = re.compile(rb'[ \t\n]*')
    STR_RUN = re.compile(rb'[^"\\\x00-\x1f]+')
    DIGITS = re.compile(rb'[0-9]*')
    HEX = set(b'0123456789abcdefABCDEF')
    DIG = set(b'0123456789')
    SIMPLE = {ord('"'): '"', ord('\\'): '\\', ord('/'): '/', ord('b'): '\b',
              ord('f'): '\f', ord('n'): '\n', ord('r'): '\r', ord('t'): '\t'}

    class PErr(Exception):
        pass

    state = {'sur': None, 'dup': None}

    def err(p):
        raise PErr(p)

    def ws(i):
        return WS.match(data, i).end()

    table = {}
    for c in range(32):
        table[c] = '\\u%04x' % c
    table[8] = '\\b'; table[12] = '\\f'; table[10] = '\\n'; table[13] = '\\r'; table[9] = '\\t'
    table[ord('"')] = '\\"'; table[ord('\\')] = '\\\\'

    def canon(s):
        return '"' + s.translate(table) + '"'

    def pstring(i):
        i += 1
        toks = []
        while True:
            m = STR_RUN.match(data, i)
            if m:
                toks.append(data[i:m.end()].decode('utf-8'))
                i = m.end()
            if i >= n:
                err(n)
            c = data[i]
            if c == 34:
                i += 1
                break
            if c == 92:
                if i + 1 >= n:
                    err(n)
                e = data[i + 1]
                if e in SIMPLE:
                    toks.append(SIMPLE[e])
                    i += 2
                elif e == 117:
                    for k in range(2, 6):
                        p = i + k
                        if p >= n:
                            err(n)
                        if data[p] not in HEX:
                            err(p)
                    v = int(data[i + 2:i + 6], 16)
                    toks.append((i, v))
                    i += 6
                else:
                    err(i + 1)
            else:
                err(i)
        out = []
        j = 0
        L = len(toks)
        while j < L:
            t = toks[j]
            if type(t) is str:
                out.append(t)
                j += 1
                continue
            off, v = t
            if 0xD800 <= v <= 0xDBFF and j + 1 < L and type(toks[j + 1]) is tuple and 0xDC00 <= toks[j + 1][1] <= 0xDFFF:
                out.append(chr(0x10000 + (v - 0xD800) * 0x400 + (toks[j + 1][1] - 0xDC00)))
                j += 2
                continue
            if 0xD800 <= v <= 0xDFFF:
                if state['sur'] is None:
                    state['sur'] = off
            out.append(chr(v))
            j += 1
        return ''.join(out), i

    def pnumber(i):
        start = i
        if data[i] == 45:
            i += 1
            if i >= n:
                err(n)
        c = data[i]
        if c == 48:
            i += 1
        elif 49 <= c <= 57:
            i = DIGITS.match(data, i).end()
        else:
            err(i)
        if i < n and data[i] == 46:
            i += 1
            if i >= n:
                err(n)
            if data[i] not in DIG:
                err(i)
            i = DIGITS.match(data, i).end()
        if i < n and data[i] in (101, 69):
            i += 1
            if i < n and data[i] in (43, 45):
                i += 1
            if i >= n:
                err(n)
            if data[i] not in DIG:
                err(i)
            i = DIGITS.match(data, i).end()
        return data[start:i].decode('ascii'), i

    def pvalue(i):
        if i >= n:
            err(n)
        c = data[i]
        if c == 123:
            return pobject(i)
        if c == 91:
            return parray(i)
        if c == 34:
            s, i = pstring(i)
            return canon(s), i
        if c == 45 or 48 <= c <= 57:
            return pnumber(i)
        for w in (b'true', b'false', b'null'):
            if c == w[0]:
                for k in range(len(w)):
                    if i + k >= n:
                        err(n)
                    if data[i + k] != w[k]:
                        err(i + k)
                return w.decode(), i + len(w)
        err(i)

    def pobject(i):
        i = ws(i + 1)
        if i < n and data[i] == 125:
            return '{}', i + 1
        members = []
        seen = set()
        while True:
            if i >= n:
                err(n)
            if data[i] != 34:
                err(i)
            key, i = pstring(i)
            if key in seen:
                if state['dup'] is None:
                    state['dup'] = key
            seen.add(key)
            i = ws(i)
            if i >= n:
                err(n)
            if data[i] != 58:
                err(i)
            i = ws(i + 1)
            val, i = pvalue(i)
            members.append((key, val))
            i = ws(i)
            if i >= n:
                err(n)
            c = data[i]
            if c == 44:
                i = ws(i + 1)
                continue
            if c == 125:
                i += 1
                break
            err(i)
        members.sort(key=lambda x: x[0])
        return '{' + ','.join(canon(k) + ':' + v for k, v in members) + '}', i

    def parray(i):
        i = ws(i + 1)
        if i < n and data[i] == 93:
            return '[]', i + 1
        elems = []
        while True:
            v, i = pvalue(i)
            elems.append(v)
            i = ws(i)
            if i >= n:
                err(n)
            c = data[i]
            if c == 44:
                i = ws(i + 1)
                continue
            if c == 93:
                i += 1
                break
            err(i)
        return '[' + ','.join(elems) + ']', i

    try:
        i = ws(0)
        v, i = pvalue(i)
        i = ws(i)
        if i < n:
            err(i)
    except PErr as e:
        sys.stdout.write('ERROR %d\n' % e.args[0])
        return
    if state['sur'] is not None:
        sys.stdout.write('SURROGATE %d\n' % state['sur'])
        return
    if state['dup'] is not None:
        sys.stdout.buffer.write(('DUPLICATE ' + canon(state['dup']) + '\n').encode('utf-8'))
        return
    sys.stdout.buffer.write((v + '\n').encode('utf-8'))

main()
```