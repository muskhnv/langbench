import sys

def main():
    try:
        sys.set_int_max_str_digits(0)
    except AttributeError:
        pass
    data = sys.stdin.read().split()
    a = int(data[0])
    b = int(data[1])
    p = a * b
    sys.stdout.write(str(p) + "\n")

main()
