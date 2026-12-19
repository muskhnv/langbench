Go's `math/big` package handles arbitrary-precision integers, so the whole task reduces to parsing, multiplying and printing:

- **Reading input:** use a `bufio.Reader` and read whitespace-separated tokens with `fmt.Fscan`. This avoids the default 64KB `Scanner` line limit; at 20,000 digits per line it would be fine anyway.
- **Multiplying:** `big.Int` multiplication uses Karatsuba, which is fast enough for 20,000-digit operands.
- **Printing:** `String()` produces the decimal form. A zero product is printed as `0`, never `-0`, so no special handling is needed.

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
	var s1, s2 string
	fmt.Fscan(r, &s1, &s2)
	a, ok1 := new(big.Int).SetString(s1, 10)
	b, ok2 := new(big.Int).SetString(s2, 10)
	if !ok1 || !ok2 {
		fmt.Println("0")
		return
	}
	c := new(big.Int).Mul(a, b)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	w.WriteString(c.String())
	w.WriteString("\n")
}
```