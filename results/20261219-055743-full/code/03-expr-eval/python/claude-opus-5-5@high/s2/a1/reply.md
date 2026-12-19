The program checks the whole line's syntax first and checks division by zero only after that. It uses a recursive-descent parser over a token list.

**Tokenising.** Only digits, `+ - * / % ( )`, spaces and tabs are allowed. Any other character (including `\r`) gives `ERROR syntax`. Because whitespace separates tokens, input like `1 2` produces two integers in a row, which the grammar rejects.

**Parsing and evaluating.** Values are computed while parsing.
- If a `/` or `%` has a zero right operand, the program records a flag, uses `0` as the result and keeps going. This means a later syntax error still takes priority.
- At the end of the line, a syntax error prints `ERROR syntax`. Otherwise a set flag prints `ERROR division by zero`. Otherwise the value is printed.

**C-style division.** The quotient is `|a| // |b|`, made negative when the operand signs differ, which truncates toward zero. The remainder is `a - b*q`, which takes the sign of the dividend.

**Recursion depth.**
- A run of unary minuses is counted in a loop and applied as a parity, so it adds no recursion.
- Each parenthesis level costs about four stack frames. At 1000 levels that is about 4000 frames.
- The parser runs in a thread with a large stack and a raised recursion limit, so this depth is safe.

```python
import sys
import threading

class SyntaxErr(Exception):
    pass

def main():
    data = sys.stdin.buffer.read()
    if not data:
        return
    lines = data.split(b'\n')
    if lines and lines[-1] == b'':
        lines.pop()
    out = []
    allowed_ops = set(b'+-*/%()')
    for line in lines:
        # tokenize
        toks = []
        ok = True
        i = 0
        n = len(line)
        while i < n:
            c = line[i]
            if c == 32 or c == 9:
                i += 1
            elif 48 <= c <= 57:
                j = i
                while j < n and 48 <= line[j] <= 57:
                    j += 1
                toks.append(int(line[i:j]))
                i = j
            elif c in allowed_ops:
                toks.append(chr(c))
                i += 1
            else:
                ok = False
                break
        if not ok or not toks:
            out.append("ERROR syntax")
            continue
        pos = [0]
        divz = [False]
        T = len(toks)

        def peek():
            p = pos[0]
            return toks[p] if p < T else None

        def expr():
            v = term()
            while True:
                t = peek()
                if t == '+' or t == '-':
                    pos[0] += 1
                    w = term()
                    v = v + w if t == '+' else v - w
                else:
                    return v

        def term():
            v = unary()
            while True:
                t = peek()
                if t == '*' or t == '/' or t == '%':
                    pos[0] += 1
                    w = unary()
                    if t == '*':
                        v = v * w
                    else:
                        if w == 0:
                            divz[0] = True
                            v = 0
                        else:
                            q = abs(v) // abs(w)
                            if (v < 0) != (w < 0):
                                q = -q
                            if t == '/':
                                v = q
                            else:
                                v = v - w * q
                else:
                    return v

        def unary():
            cnt = 0
            while peek() == '-':
                pos[0] += 1
                cnt += 1
            v = primary()
            return -v if cnt & 1 else v

        def primary():
            t = peek()
            if t is None:
                raise SyntaxErr()
            if isinstance(t, int):
                pos[0] += 1
                return t
            if t == '(':
                pos[0] += 1
                v = expr()
                if peek() != ')':
                    raise SyntaxErr()
                pos[0] += 1
                return v
            raise SyntaxErr()

        try:
            v = expr()
            if pos[0] != T:
                raise SyntaxErr()
        except SyntaxErr:
            out.append("ERROR syntax")
            continue
        if divz[0]:
            out.append("ERROR division by zero")
        else:
            out.append(str(v))
    sys.stdout.write("\n".join(out) + ("\n" if out else ""))

sys.setrecursionlimit(1000000)
threading.stack_size(512 * 1024 * 1024)
th = threading.Thread(target=main)
th.start()
th.join()
```