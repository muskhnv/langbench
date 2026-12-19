import sys

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def solve(data: str) -> str:
    a, b = data.split()[:2]
    return f"{int(a) * int(b)}\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
