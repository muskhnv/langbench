The program relies on Python's built-in arbitrary-precision integers, which multiply large operands with Karatsuba. The one wrinkle is Python 3.12's default limit on int-to-string conversion (4300 digits), which would reject 20 000-digit inputs and the ~40 000-digit product. The code lifts that limit before parsing or printing, if the function exists.

```python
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
```