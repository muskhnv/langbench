import sys

PAIRS = {")": "(", "]": "[", "}": "{"}


def check(line: str) -> str:
    stack = []  # (char, col)
    in_str = esc = False
    str_col = 0
    for col, ch in enumerate(line, 1):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str, str_col = True, col
        elif ch in "([{":
            stack.append((ch, col))
        elif ch in ")]}":
            if not stack or stack[-1][0] != PAIRS[ch]:
                return f"ERR {col} unexpected {ch}"
            stack.pop()
    if in_str:
        return f"ERR {str_col} unterminated string"
    if stack:
        return f"ERR {stack[0][1]} unclosed {stack[0][0]}"
    return "OK"


def solve(data: str) -> str:
    lines = data.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return "".join(check(ln) + "\n" for ln in lines)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
