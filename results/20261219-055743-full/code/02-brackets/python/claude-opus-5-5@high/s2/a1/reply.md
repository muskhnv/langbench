Each line is scanned left to right with a stack of open brackets, and the first problem found is reported.

**Outside a string:**
- An opening bracket is pushed onto the stack together with its column.
- A closing bracket must match the top of the stack. If it doesn't, or the stack is empty, we print `ERR <col> unexpected <char>` and stop scanning that line.
- A `"` starts a string, and we remember its column.

**Inside a string:**
- A backslash skips the next character. If the backslash is the last character of the line, it skips nothing.
- A `"` ends the string.

**After the line is scanned:**
1. If we are still inside a string, print `ERR <col> unterminated string` with the column of the opening `"`.
2. Otherwise, if the stack is not empty, print `ERR <col> unclosed <char>`. The bottom of the stack is the leftmost bracket still open, so that is the one reported.
3. Otherwise, print `OK`.

**Input handling:**
- Input is split on `\n`. If the input ends with a newline, the empty piece after it is not counted as a line.
- A stray trailing `\r` is stripped, as a precaution against CRLF line endings.

```python
import sys

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    if not data:
        return
    lines = data.split('\n')
    if data.endswith('\n'):
        lines.pop()
    out = []
    match = {')': '(', ']': '[', '}': '{'}
    for line in lines:
        if line.endswith('\r'):
            line = line[:-1]
        stack = []
        n = len(line)
        i = 0
        err = None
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
                if not stack or stack[-1][0] != match[c]:
                    err = "ERR %d unexpected %s" % (i + 1, c)
                    break
                stack.pop()
            i += 1
        if err is None:
            if in_str:
                err = "ERR %d unterminated string" % str_col
            elif stack:
                err = "ERR %d unclosed %s" % (stack[0][1], stack[0][0])
            else:
                err = "OK"
        out.append(err)
    sys.stdout.write('\n'.join(out) + ('\n' if out else ''))

main()
```