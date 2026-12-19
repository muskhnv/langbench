Each line is scanned once, left to right, keeping a stack of open brackets and a flag for being inside a string.

**Finding the relevant characters.** A regular expression jumps straight to the characters that matter: the six brackets, `"` and `\`. Everything else is skipped without a Python-level step per character.

**Inside a string:**
- A backslash causes the character right after it to be ignored, whatever it is.
- A `"` that has not been escaped ends the string.
- Brackets are ignored.
- A backslash at the very end of the line escapes nothing, so the string stays unterminated.

**Outside a string:**
- A `"` opens a string, and its column is remembered.
- An opening bracket is pushed onto the stack together with its column.
- A closing bracket must match the top of the stack. If it doesn't, or the stack is empty, the program reports `unexpected` and stops scanning that line.
- A backslash is an ordinary character.

**At the end of the line:**
1. If still inside a string, report `unterminated string` at the opening `"`.
2. Otherwise, if the stack is not empty, report `unclosed` for its bottom element, which is the leftmost bracket still open.
3. Otherwise, print `OK`.

**Line handling.** Input is read as bytes and split on `\n`. A trailing empty piece left by the final newline is dropped. A trailing `\r` is stripped defensively. A last line without a terminating `\n` is still processed.

```python
import sys, re

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    pat = re.compile(r'[()\[\]{}"\\]')
    match = {')': '(', ']': '[', '}': '{'}
    out = []
    for line in lines:
        if line.endswith('\r'):
            line = line[:-1]
        stack = []
        in_str = False
        str_col = 0
        skip = -1
        err = None
        for m in pat.finditer(line):
            p = m.start()
            if p < skip:
                continue
            c = line[p]
            if in_str:
                if c == '\\':
                    skip = p + 2
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
                str_col = p + 1
            elif c == '\\':
                continue
            elif c in '([{':
                stack.append((c, p + 1))
            else:
                if not stack or stack[-1][0] != match[c]:
                    err = "ERR %d unexpected %s" % (p + 1, c)
                    break
                stack.pop()
        if err is not None:
            out.append(err)
        elif in_str:
            out.append("ERR %d unterminated string" % str_col)
        elif stack:
            out.append("ERR %d unclosed %s" % (stack[0][1], stack[0][0]))
        else:
            out.append("OK")
    if out:
        sys.stdout.write("\n".join(out) + "\n")

main()
```