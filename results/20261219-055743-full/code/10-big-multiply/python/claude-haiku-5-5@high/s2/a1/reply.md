The approach is to parse both integers with Python's built-in arbitrary-precision `int`, multiply them, and print the result. Python 3.12 limits int-to-string conversion to 4300 digits by default, so the program lifts that limit first, since the inputs can have up to 20,000 digits and the product up to 40,000. Python's multiplication (Karatsuba for large operands) handles the arithmetic, and a product of zero never prints as `-0` because integers have no negative zero.

```python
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
```