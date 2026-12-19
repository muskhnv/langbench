import sys

def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    data = sys.stdin.read().split()
    a = int(data[0])
    b = int(data[1])
    sys.stdout.write(str(a * b) + "\n")

main()
