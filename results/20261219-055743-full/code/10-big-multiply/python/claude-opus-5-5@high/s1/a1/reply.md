Python's built-in integers have arbitrary precision, so the multiplication itself is simple.

Python 3.11 and later refuse to convert integers with more than 4300 digits to or from strings by default. Both inputs (up to 20 000 digits) and the product (up to 40 000 digits) exceed that, so the program removes the limit with `sys.set_int_max_str_digits(0)`. The conversions at these sizes take well under a second.

When the product is zero, Python prints `0`, never `-0`, so the output format is satisfied automatically.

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
    p = a * b
    sys.stdout.write(str(p) + "\n")

main()
```