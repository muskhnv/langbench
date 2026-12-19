Python's built-in integers have arbitrary precision, so the multiplication itself needs no special code.

The one catch is a limit added in Python 3.11. By default, converting between `str` and `int` is refused for numbers longer than 4300 digits. Calling `sys.set_int_max_str_digits(0)` removes that limit, which is needed here because inputs can have 20,000 digits and the product up to 40,000.

Zero needs no special handling. Any product equal to zero is the integer `0`, which prints as `0`, never `-0`. The sign of the product comes out correctly on its own.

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

main()
```