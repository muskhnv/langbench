```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"sort"
	"strings"
)

var balances = make(map[string]int64)
var out *bufio.Writer

// parseAmount returns the amount in cents if valid and > 0.
func parseAmount(s string) (int64, bool) {
	intPart := s
	frac := ""
	hasDot := false
	if i := strings.IndexByte(s, '.'); i >= 0 {
		intPart = s[:i]
		frac = s[i+1:]
		hasDot = true
	}
	if len(intPart) < 1 || len(intPart) > 15 {
		return 0, false
	}
	for i := 0; i < len(intPart); i++ {
		if intPart[i] < '0' || intPart[i] > '9' {
			return 0, false
		}
	}
	if hasDot {
		if len(frac) < 1 || len(frac) > 2 {
			return 0, false
		}
		for i := 0; i < len(frac); i++ {
			if frac[i] < '0' || frac[i] > '9' {
				return 0, false
			}
		}
	}
	var v int64
	for i := 0; i < len(intPart); i++ {
		v = v*10 + int64(intPart[i]-'0')
	}
	var f int64
	if len(frac) == 1 {
		f = int64(frac[0]-'0') * 10
	} else if len(frac) == 2 {
		f = int64(frac[0]-'0')*10 + int64(frac[1]-'0')
	}
	cents := v*100 + f
	if cents <= 0 {
		return 0, false
	}
	return cents, true
}

func process(line string) {
	fields := strings.Fields(line)
	if len(fields) == 0 {
		return
	}
	cmd := fields[0]
	args := fields[1:]
	switch cmd {
	case "OPEN":
		if len(args) != 1 {
			fmt.Fprintln(out, "ERR bad command")
			return
		}
		name := args[0]
		if _, ok := balances[name]; ok {
			fmt.Fprintln(out, "ERR account exists")
			return
		}
		balances[name] = 0
		fmt.Fprintln(out, "OK")
	case "DEPOSIT":
		if len(args) != 2 {
			fmt.Fprintln(out, "ERR bad command")
			return
		}
		name := args[0]
		amt, ok := parseAmount(args[1])
		if !ok {
			fmt.Fprintln(out, "ERR invalid amount")
			return
		}
		if _, ok := balances[name]; !ok {
			fmt.Fprintln(out, "ERR no such account")
			return
		}
		balances[name] += amt
		fmt.Fprintln(out, "OK")
	case "WITHDRAW":
		if len(args) != 2 {
			fmt.Fprintln(out, "ERR bad command")
			return
		}
		name := args[0]
		amt, ok := parseAmount(args[1])
		if !ok {
			fmt.Fprintln(out, "ERR invalid amount")
			return
		}
		bal, ok := balances[name]
		if !ok {
			fmt.Fprintln(out, "ERR no such account")
			return
		}
		if amt > bal {
			fmt.Fprintln(out, "ERR insufficient funds")
			return
		}
		balances[name] = bal - amt
		fmt.Fprintln(out, "OK")
	case "TRANSFER":
		if len(args) != 3 {
			fmt.Fprintln(out, "ERR bad command")
			return
		}
		from := args[0]
		to := args[1]
		amt, ok := parseAmount(args[2])
		if !ok {
			fmt.Fprintln(out, "ERR invalid amount")
			return
		}
		fbal, ok := balances[from]
		if !ok {
			fmt.Fprintln(out, "ERR no such account")
			return
		}
		tbal, ok := balances[to]
		if !ok {
			fmt.Fprintln(out, "ERR no such account")
			return
		}
		if from == to {
			fmt.Fprintln(out, "ERR same account")
			return
		}
		if amt > fbal {
			fmt.Fprintln(out, "ERR insufficient funds")
			return
		}
		balances[from] = fbal - amt
		balances[to] = tbal + amt
		fmt.Fprintln(out, "OK")
	default:
		fmt.Fprintln(out, "ERR bad command")
	}
}

func main() {
	out = bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()

	reader := bufio.NewReaderSize(os.Stdin, 1<<16)
	for {
		line, err := reader.ReadString('\n')
		if len(line) > 0 {
			process(line)
		}
		if err != nil {
			break
		}
	}

	names := make([]string, 0, len(balances))
	for k := range balances {
		names = append(names, k)
	}
	sort.Strings(names)
	fmt.Fprintln(out, "BALANCES")
	for _, n := range names {
		c := balances[n]
		fmt.Fprintf(out, "%s %d.%02d\n", n, c/100, c%100)
	}
}
```