This uses `math/big`, which handles the sign and multiplies with Karatsuba, so 20,000-digit operands are quick. `fmt.Fscan` reads the two tokens and skips surrounding whitespace. `big.Int` never produces a `-0`, so a zero product prints as `0`.

```go
package main

import (
	"bufio"
	"fmt"
	"math/big"
	"os"
)

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	writer := bufio.NewWriter(os.Stdout)
	defer writer.Flush()

	var s1, s2 string
	fmt.Fscan(reader, &s1, &s2)

	a := new(big.Int)
	b := new(big.Int)
	if _, ok := a.SetString(s1, 10); !ok {
		a.SetInt64(0)
	}
	if _, ok := b.SetString(s2, 10); !ok {
		b.SetInt64(0)
	}

	c := new(big.Int).Mul(a, b)
	fmt.Fprintln(writer, c.String())
}
```