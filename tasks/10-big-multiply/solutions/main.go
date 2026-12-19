package main

import (
	"bufio"
	"fmt"
	"math/big"
	"os"
)

func main() {
	in := bufio.NewReader(os.Stdin)
	var sa, sb string
	if _, err := fmt.Fscan(in, &sa, &sb); err != nil {
		panic(err)
	}
	a, ok := new(big.Int).SetString(sa, 10)
	if !ok {
		panic("bad integer: " + sa)
	}
	b, ok := new(big.Int).SetString(sb, 10)
	if !ok {
		panic("bad integer: " + sb)
	}
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	out.WriteString(a.Mul(a, b).String()) // big.Int never prints "-0"
	out.WriteByte('\n')
}
