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
