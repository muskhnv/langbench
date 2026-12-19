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
