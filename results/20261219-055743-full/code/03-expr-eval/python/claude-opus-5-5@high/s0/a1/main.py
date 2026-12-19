import sys
import threading

class SynErr(Exception):
    pass

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    opchars = set('+-*/%()')
    digits = set('0123456789')

    for line in lines:
        # tokenize
        toks = []
        i = 0
        n = len(line)
        ok = True
        while i < n:
            c = line[i]
            if c == ' ' or c == '\t':
                i += 1
            elif c in digits:
                j = i
                while j < n and line[j] in digits:
                    j += 1
                toks.append(int(line[i:j]))
                i = j
            elif c in opchars:
                toks.append(c)
                i += 1
            else:
                ok = False
                break
        if not ok or not toks:
            out.append("ERROR syntax")
            continue
        toks.append(None)
        pos = [0]
        divz = [False]

        def expr():
            v = term()
            while True:
                t = toks[pos[0]]
                if t == '+':
                    pos[0] += 1
                    v = v + term()
                elif t == '-':
                    pos[0] += 1
                    v = v - term()
                else:
                    return v

        def term():
            v = unary()
            while True:
                t = toks[pos[0]]
                if t == '*':
                    pos[0] += 1
                    v = v * unary()
                elif t == '/' or t == '%':
                    pos[0] += 1
                    b = unary()
                    if b == 0:
                        divz[0] = True
                        v = 0
                    else:
                        q = abs(v) // abs(b)
                        if (v < 0) != (b < 0):
                            q = -q
                        if t == '/':
                            v = q
                        else:
                            v = v - b * q
                else:
                    return v

        def unary():
            cnt = 0
            while toks[pos[0]] == '-':
                cnt += 1
                pos[0] += 1
            v = primary()
            return -v if cnt & 1 else v

        def primary():
            t = toks[pos[0]]
            if t is None:
                raise SynErr()
            if isinstance(t, int):
                pos[0] += 1
                return t
            if t == '(':
                pos[0] += 1
                v = expr()
                if toks[pos[0]] != ')':
                    raise SynErr()
                pos[0] += 1
                return v
            raise SynErr()

        try:
            v = expr()
            if toks[pos[0]] is not None:
                raise SynErr()
        except SynErr:
            out.append("ERROR syntax")
            continue
        if divz[0]:
            out.append("ERROR division by zero")
        else:
            out.append(str(v))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))

sys.setrecursionlimit(200000)
threading.stack_size(512 * 1024 * 1024)
th = threading.Thread(target=main)
th.start()
th.join()
