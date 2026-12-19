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
