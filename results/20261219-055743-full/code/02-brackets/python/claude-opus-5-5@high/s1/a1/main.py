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
