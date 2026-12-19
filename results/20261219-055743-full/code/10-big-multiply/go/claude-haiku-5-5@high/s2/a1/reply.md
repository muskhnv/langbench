This uses Go's standard `math/big` package, which implements Karatsuba multiplication and handles 20,000-digit operands easily. `big.Int` normalises zero, so the output never contains `-0`.

```go
package main

import (
	"bufio"
	"fmt"
	"math/big"
	"os"
)

func main() {
	reader := bufio.NewReader(os.Stdin)
	var a, b string
	fmt.Fscan(reader, &a, &b)

	x := new(big.Int)
	y := new(big.Int)
	x.SetString(a, 10)
	y.SetString(b, 10)

	z := new(big.Int).Mul(x, y)

	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	fmt.Fprintln(w, z.String())
}
```