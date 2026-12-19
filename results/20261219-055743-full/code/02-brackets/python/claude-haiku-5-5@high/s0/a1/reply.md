```python
import sys

def check_line(s):
    n = len(s)
    stack = []  # list of (char, col)
    pairs = {')': '(', ']': '[', '}': '{'}
    i = 0
    while i < n:
        c = s[i]
        col = i + 1
        if c == '"':
            # Skip string content
            j = i + 1
            terminated = False
            while j < n:
                d = s[j]
                if d == '\\':
                    if j + 1 < n:
                        j += 2
                    else:
                        j += 1
                elif d == '"':
                    terminated = True
                    break
                else:
                    j += 1
            if not terminated:
                return "ERR %d unterminated string" % col
            i = j + 1
            continue
        if c in '([{':
            stack.append((c, col))
        elif c in ')]}':
            if not stack or stack[-1][0] != pairs[c]:
                return "ERR %d unexpected %s" % (col, c)
            stack.pop()
        i += 1
    if stack:
        ch, col = stack[0]
        return "ERR %d unclosed %s" % (col, ch)
    return "OK"

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    if data == "":
        return
    lines = data.split('\n')
    if data.endswith('\n'):
        lines = lines[:-1]
    out = []
    for line in lines:
        out.append(check_line(line))
    if out:
        sys.stdout.write("\n".join(out) + "\n")

main()
```