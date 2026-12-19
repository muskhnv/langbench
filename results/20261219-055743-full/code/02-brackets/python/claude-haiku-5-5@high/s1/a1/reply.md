```python
import sys


def check(line):
    n = len(line)
    stack = []
    in_string = False
    str_col = 0
    i = 0
    while i < n:
        c = line[i]
        if in_string:
            if c == '\\':
                # Backslash escapes the next character if one exists.
                i += 2 if i + 1 < n else 1
                continue
            if c == '"':
                in_string = False
            i += 1
            continue
        if c == '"':
            in_string = True
            str_col = i + 1
        elif c in '([{':
            stack.append((c, i + 1))
        elif c in ')]}':
            want = {')': '(', ']': '[', '}': '{'}[c]
            if not stack or stack[-1][0] != want:
                return "ERR %d unexpected %s" % (i + 1, c)
            stack.pop()
        i += 1
    if in_string:
        return "ERR %d unterminated string" % str_col
    if stack:
        ch, col = stack[0]
        return "ERR %d unclosed %s" % (col, ch)
    return "OK"


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = [check(line) for line in lines]
    if out:
        sys.stdout.write("\n".join(out) + "\n")
    sys.exit(0)


main()
```