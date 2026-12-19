```python
import sys

class PErr(Exception):
    def __init__(self, pos):
        self.pos = pos

HEXB = frozenset(b'0123456789abcdefABCDEF')
DIGB = frozenset(b'0123456789')

ESC = {0x22: '"', 0x5c: '\\', 0x2f: '/', 0x62: '\b',
       0x66: '\f', 0x6e: '\n', 0x72: '\r', 0x74: '\t'}


def canon(s):
    out = []
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif o == 8:
            out.append('\\b')
        elif o == 12:
            out.append('\\f')
        elif o == 10:
            out.append('\\n')
        elif o == 13:
            out.append('\\r')
        elif o == 9:
            out.append('\\t')
        elif o < 0x20:
            out.append('\\u%04x' % o)
        else:
            out.append(ch)
    return '"' + ''.join(out) + '"'


class P:
    def __init__(self, b):
        self.b = b
        self.n = len(b)
        self.i = 0
        self.surr = None
        self.dup = None

    def err(self, idx=None):
        if idx is None:
            idx = self.i
        raise PErr(min(idx, self.n))

    def mark(self, idx):
        if self.surr is None or idx < self.surr:
            self.surr = idx

    def ws(self):
        b = self.b
        n = self.n
        i = self.i
        while i < n and b[i] in (32, 9, 10):
            i += 1
        self.i = i

    def hex4(self, idx):
        b = self.b
        if idx + 4 > self.n:
            return None
        for k in range(idx, idx + 4):
            if b[k] not in HEXB:
                return None
        return int(b[idx:idx + 4].decode('ascii'), 16)

    def value(self):
        b = self.b
        if self.i >= self.n:
            self.err()
        c = b[self.i]
        if c == 0x7b:
            return self.obj()
        if c == 0x5b:
            return self.arr()
        if c == 0x22:
            return canon(self.string())
        if c == 0x2d or c in DIGB:
            return self.number()
        if c == 0x74:
            self.lit('true')
            return 'true'
        if c == 0x66:
            self.lit('false')
            return 'false'
        if c == 0x6e:
            self.lit('null')
            return 'null'
        self.err()

    def lit(self, w):
        for ch in w.encode('ascii'):
            if self.i < self.n and self.b[self.i] == ch:
                self.i += 1
            else:
                self.err()

    def number(self):
        b = self.b
        n = self.n
        s = self.i
        i = s
        if b[i] == 0x2d:
            i += 1
        if i >= n:
            self.err(i)
        if b[i] == 0x30:
            i += 1
        elif 0x31 <= b[i] <= 0x39:
            while i < n and b[i] in DIGB:
                i += 1
        else:
            self.err(i)
        if i < n and b[i] == 0x2e:
            i += 1
            if i >= n or b[i] not in DIGB:
                self.err(i)
            while i < n and b[i] in DIGB:
                i += 1
        if i < n and b[i] in (0x65, 0x45):
            i += 1
            if i < n and b[i] in (0x2b, 0x2d):
                i += 1
            if i >= n or b[i] not in DIGB:
                self.err(i)
            while i < n and b[i] in DIGB:
                i += 1
        self.i = i
        return b[s:i].decode('ascii')

    def string(self):
        b = self.b
        n = self.n
        i = self.i + 1
        out = []
        while True:
            if i >= n:
                self.err(n)
            c = b[i]
            if c == 0x22:
                i += 1
                break
            if c == 0x5c:
                if i + 1 >= n:
                    self.err(n)
                d = b[i + 1]
                if d == 0x75:
                    v = self.hex4(i + 2)
                    if v is None:
                        k = i + 2
                        while k < n and k < i + 6 and b[k] in HEXB:
                            k += 1
                        self.err(k)
                    if 0xD800 <= v <= 0xDBFF:
                        w = None
                        if i + 8 <= n and b[i + 6] == 0x5c and b[i + 7] == 0x75:
                            w = self.hex4(i + 8)
                        if w is not None and 0xDC00 <= w <= 0xDFFF:
                            out.append(chr(0x10000 + (v - 0xD800) * 0x400 + (w - 0xDC00)))
                            i += 12
                        else:
                            self.mark(i)
                            out.append('\ufffd')
                            i += 6
                    elif 0xDC00 <= v <= 0xDFFF:
                        self.mark(i)
                        out.append('\ufffd')
                        i += 6
                    else:
                        out.append(chr(v))
                        i += 6
                else:
                    if d in ESC:
                        out.append(ESC[d])
                        i += 2
                    else:
                        self.err(i + 1)
            elif c < 0x20:
                self.err(i)
            else:
                j = i
                while j < n and b[j] >= 0x20 and b[j] != 0x22 and b[j] != 0x5c:
                    j += 1
                out.append(b[i:j].decode('utf-8'))
                i = j
        self.i = i
        return ''.join(out)

    def obj(self):
        b = self.b
        n = self.n
        self.i += 1
        self.ws()
        if self.i >= n:
            self.err()
        if b[self.i] == 0x7d:
            self.i += 1
            return '{}'
        members = []
        seen = set()
        while True:
            if self.i >= n or b[self.i] != 0x22:
                self.err()
            key = self.string()
            if key in seen:
                if self.dup is None:
                    self.dup = key
            seen.add(key)
            self.ws()
            if self.i >= n or b[self.i] != 0x3a:
                self.err()
            self.i += 1
            self.ws()
            v = self.value()
            members.append((key, v))
            self.ws()
            if self.i >= n:
                self.err()
            c = b[self.i]
            if c == 0x2c:
                self.i += 1
                self.ws()
                continue
            if c == 0x7d:
                self.i += 1
                break
            self.err()
        members.sort(key=lambda m: m[0])
        return '{' + ','.join(canon(k) + ':' + v for k, v in members) + '}'

    def arr(self):
        b = self.b
        n = self.n
        self.i += 1
        self.ws()
        if self.i >= n:
            self.err()
        if b[self.i] == 0x5d:
            self.i += 1
            return '[]'
        items = []
        while True:
            items.append(self.value())
            self.ws()
            if self.i >= n:
                self.err()
            c = b[self.i]
            if c == 0x2c:
                self.i += 1
                self.ws()
                continue
            if c == 0x5d:
                self.i += 1
                break
            self.err()
        return '[' + ','.join(items) + ']'


def main():
    sys.setrecursionlimit(10000)
    b = sys.stdin.buffer.read()
    p = P(b)
    try:
        p.ws()
        res = p.value()
        p.ws()
        if p.i != p.n:
            p.err()
    except PErr as e:
        sys.stdout.write("ERROR %d\n" % e.pos)
        sys.stdout.flush()
        return
    if p.surr is not None:
        line = "SURROGATE %d" % p.surr
    elif p.dup is not None:
        line = "DUPLICATE " + canon(p.dup)
    else:
        line = res
    sys.stdout.buffer.write((line + "\n").encode('utf-8'))
    sys.stdout.flush()


if __name__ == '__main__':
    main()
```