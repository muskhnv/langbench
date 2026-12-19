import sys

def main():
    try:
        sys.set_int_max_str_digits(0)
    except AttributeError:
        pass
    data = sys.stdin.read().split()
    a = int(data[0])
    b = int(data[1])
    sys.stdout.write(str(a * b) + "\n")
    sys.stdout.flush()

main()
sys.exit(0)
