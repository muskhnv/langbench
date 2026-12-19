import sys

def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    data = sys.stdin.read().split()
    a = int(data[0])
    b = int(data[1])
    product = a * b
    sys.stdout.write(str(product) + "\n")

main()
