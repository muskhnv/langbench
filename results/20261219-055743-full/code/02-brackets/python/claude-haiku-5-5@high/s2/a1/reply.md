```python
import sys


def check_line(line):
    stack = []  # list of (char, col), leftmost first
    in_string = False
    string_start = 0
    pairs = {')': '(', ']': '[', '}': '{'}
    n = len(line)
    i = 0
    while i < n:
        c = line[i]
        col = i + 1
        if in_string:
            if c == '\\':
                # escapes the next character if there is one on this line
                if i + 1 < n:
                    i += 2
                    continue
                else:
                    i += 1
                    continue
            elif c == '"':
                in_string = False
            i += 1
            continue
        # outside string
        if c == '"':
            in_string = True
            string_start = col
        elif c in '([{':
            stack.append((c, col))
        elif c in ')]}':
            if not stack or stack[-1][0] != pairs[c]:
                return "ERR %d unexpected %s" % (col, c)
            stack.pop()
        i += 1

    if in_string:
        return "ERR %d unterminated string" % string_start
    if stack:
        ch, col = stack[0]
        return "ERR %d unclosed %s" % (col, ch)
    return "OK"


def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    if not data:
        return
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    for line in lines:
        out.append(check_line(line))
    if out:
        sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
    sys.exit(0)
```