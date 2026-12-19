The approach is to use Python's built-in arbitrary-precision integers, which already use Karatsuba multiplication. Python 3.12 caps int/str conversion at 4300 digits by default, so the limit is lifted first. Otherwise parsing a 20,000-digit input or printing a 40,000-digit product would raise an error. I have not run this program.

```python
import sys

def main():
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    data = sys.stdin.read().split()
    a = int(data[0])
    b = int(data[1])
    result = a * b
    sys.stdout.write(str(result) + "\n")

main()
sys.exit(0)
```