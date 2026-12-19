Each line is scanned left to right with a stack of open brackets. Each stack entry stores the bracket and its column.

**Strings**
- A `"` starts string mode, and the program remembers the column of that quote.
- Inside a string, a backslash skips the next character, so `\"` and `\\` are handled.
- A backslash at the end of the line simply runs past the end, so the string stays unterminated, as the spec requires.
- Brackets inside strings are ignored.

**Closing brackets**
- A closing bracket must match the bracket on top of the stack.
- If it does not match, or the stack is empty, the program prints `ERR <col> unexpected <char>` and stops scanning that line.

**End of line**
- An open string takes priority, giving `ERR <col> unterminated string`.
- Otherwise, if brackets remain open, it reports the leftmost one, which is the bottom of the stack (`stack[0]`), as `ERR <col> unclosed <char>`.
- Otherwise it prints `OK`.

**Input handling**
- Input is read as bytes and split on `\n`, so a trailing newline does not produce an extra empty line.
- A final line without a newline is still checked.

```python
import sys

def check(line):
    stack = []
    pairs = {')': '(', ']': '[', '}': '{'}
    n = len(line)
    i = 0
    in_str = False
    str_col = 0
    while i < n:
        c = line[i]
        if in_str:
            if c == '\\':
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            str_col = i + 1
        elif c in '([{':
            stack.append((c, i + 1))
        elif c in ')]}':
            if not stack or stack[-1][0] != pairs[c]:
                return "ERR %d unexpected %s" % (i + 1, c)
            stack.pop()
        i += 1
    if in_str:
        return "ERR %d unterminated string" % str_col
    if stack:
        return "ERR %d unclosed %s" % (stack[0][1], stack[0][0])
    return "OK"

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    if not data:
        return
    lines = data.split('\n')
    if data.endswith('\n'):
        lines.pop()
    out = [check(l) for l in lines]
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

main()
```