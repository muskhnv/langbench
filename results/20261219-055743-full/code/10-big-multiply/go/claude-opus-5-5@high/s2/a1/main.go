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
