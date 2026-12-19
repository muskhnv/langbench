Python's built-in integers have arbitrary precision, so the multiplication itself is a single `*`.

The catch is that Python 3.11+ limits int↔str conversions to 4300 digits by default. Here the inputs can have up to 20,000 digits and the product up to 40,000 digits, so the program lifts the limit with `sys.set_int_max_str_digits(0)`.

Handling signs and zero:
- Reading with `split()` tolerates stray whitespace or trailing newlines.
- `int()` handles the optional leading `-`.
- `str()` never produces leading zeros or `-0`, so the output is already in the required format.

```python
import sys

def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    data = sys.stdin.read().split()
    a = int(data[0])
    b = int(data[1])
    sys.stdout.write(str(a * b) + "\n")

main()
```