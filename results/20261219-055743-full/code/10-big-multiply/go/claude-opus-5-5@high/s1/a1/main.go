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
