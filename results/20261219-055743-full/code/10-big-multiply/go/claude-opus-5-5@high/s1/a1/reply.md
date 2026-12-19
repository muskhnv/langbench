Go's standard library `math/big` already handles arbitrary-precision integers, so the program just parses both lines and multiplies them.

- **Input:** read the whole input and split it into whitespace-separated fields. This handles trailing newlines and `\r` characters.
- **Parsing:** `big.Int.SetString(s, 10)` accepts an optional leading `-`.
- **Multiplication:** `big.Int.Mul` uses Karatsuba for large operands. For 20 000-digit inputs this is fast.
- **Output:** `big.Int.String()` prints `0` when the product is zero, never `-0`, so the sign rule needs no special case.

```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"math/big"
	"os"
	"strings"
)

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	f := strings.Fields(string(data))
	if len(f) < 2 {
		fmt.Println("0")
		return
	}
	a := new(big.Int)
	b := new(big.Int)
	a.SetString(f[0], 10)
	b.SetString(f[1], 10)
	c := new(big.Int).Mul(a, b)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	w.WriteString(c.String())
	w.WriteString("\n")
}
```