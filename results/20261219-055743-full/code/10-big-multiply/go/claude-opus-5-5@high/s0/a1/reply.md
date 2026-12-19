Go's standard library `math/big` can do this directly: `big.Int` multiplies arbitrarily large integers, and two 20 000-digit numbers are small enough that it runs quickly.

Points to handle:
- **Reading input:** a `bufio.Reader` with a large buffer reads the two whitespace-separated tokens. `fmt.Fscan` with string arguments does this.
- **Parsing:** `SetString(s, 10)` accepts an optional leading `-`.
- **Printing:** `String()` gives the product with no leading zeros. A zero result prints as `0`, never `-0`.

```go
package main

import (
	"bufio"
	"fmt"
	"math/big"
	"os"
)

func main() {
	r := bufio.NewReaderSize(os.Stdin, 1<<20)
	var a, b string
	fmt.Fscan(r, &a, &b)
	x, _ := new(big.Int).SetString(a, 10)
	y, _ := new(big.Int).SetString(b, 10)
	if x == nil {
		x = new(big.Int)
	}
	if y == nil {
		y = new(big.Int)
	}
	z := new(big.Int).Mul(x, y)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	w.WriteString(z.String())
	w.WriteString("\n")
}
```