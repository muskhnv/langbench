```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"sort"
	"strings"
)

func isDigits(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

// parseAmount returns the amount in cents, and whether it is valid (> 0).
func parseAmount(s string) (int64, bool) {
	dot := strings.IndexByte(s, '.')
	ip := s
	fp := ""
	hasDot := false
	if dot >= 0 {
		hasDot = true
		ip = s[:dot]
		fp = s[dot+1:]
		if strings.IndexByte(fp, '.') >= 0 {
			return 0, false
		}
	}
	if len(ip) < 1 || len(ip) > 15 || !isDigits(ip) {
		return 0, false
	}
	var v int64
	for i := 0; i < len(ip); i++ {
		v = v*10 + int64(ip[i]-'0')
	}
	v *= 100
	if hasDot {
		if len(fp) < 1 || len(fp) > 2 || !isDigits(fp) {
			return 0, false
		}
		if len(fp) == 1 {
			v += int64(fp[0]-'0') * 10
		} else {
			v += int64(fp[0]-'0')*10 + int64(fp[1]-'0')
		}
	}
	if v <= 0 {
		return 0, false
	}
	return v, true
}

func main() {
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 1<<20), 1<<24)
	writer := bufio.NewWriter(os.Stdout)
	defer writer.Flush()

	accounts := make(map[string]int64)

	for scanner.Scan() {
		f := strings.Fields(scanner.Text())
		if len(f) == 0 {
			continue
		}
		switch f[0] {
		case "OPEN":
			if len(f) != 2 {
				fmt.Fprintln(writer, "ERR bad command")
				continue
			}
			name := f[1]
			if _, ok := accounts[name]; ok {
				fmt.Fprintln(writer, "ERR account exists")
				continue
			}
			accounts[name] = 0
			fmt.Fprintln(writer, "OK")
		case "DEPOSIT":
			if len(f) != 3 {
				fmt.Fprintln(writer, "ERR bad command")
				continue
			}
			amt, ok := parseAmount(f[2])
			if !ok {
				fmt.Fprintln(writer, "ERR invalid amount")
				continue
			}
			name := f[1]
			if _, ok := accounts[name]; !ok {
				fmt.Fprintln(writer, "ERR no such account")
				continue
			}
			accounts[name] += amt
			fmt.Fprintln(writer, "OK")
		case "WITHDRAW":
			if len(f) != 3 {
				fmt.Fprintln(writer, "ERR bad command")
				continue
			}
			amt, ok := parseAmount(f[2])
			if !ok {
				fmt.Fprintln(writer, "ERR invalid amount")
				continue
			}
			name := f[1]
			bal, ok := accounts[name]
			if !ok {
				fmt.Fprintln(writer, "ERR no such account")
				continue
			}
			if amt > bal {
				fmt.Fprintln(writer, "ERR insufficient funds")
				continue
			}
			accounts[name] = bal - amt
			fmt.Fprintln(writer, "OK")
		case "TRANSFER":
			if len(f) != 4 {
				fmt.Fprintln(writer, "ERR bad command")
				continue
			}
			amt, ok := parseAmount(f[3])
			if !ok {
				fmt.Fprintln(writer, "ERR invalid amount")
				continue
			}
			from, to := f[1], f[2]
			fbal, ok := accounts[from]
			if !ok {
				fmt.Fprintln(writer, "ERR no such account")
				continue
			}
			tbal, ok := accounts[to]
			if !ok {
				fmt.Fprintln(writer, "ERR no such account")
				continue
			}
			if from == to {
				fmt.Fprintln(writer, "ERR same account")
				continue
			}
			if amt > fbal {
				fmt.Fprintln(writer, "ERR insufficient funds")
				continue
			}
			accounts[from] = fbal - amt
			accounts[to] = tbal + amt
			fmt.Fprintln(writer, "OK")
		default:
			fmt.Fprintln(writer, "ERR bad command")
		}
	}

	names := make([]string, 0, len(accounts))
	for n := range accounts {
		names = append(names, n)
	}
	sort.Strings(names)

	fmt.Fprintln(writer, "BALANCES")
	for _, n := range names {
		b := accounts[n]
		fmt.Fprintf(writer, "%s %d.%02d\n", n, b/100, b%100)
	}
}
```