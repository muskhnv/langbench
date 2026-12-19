```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"sort"
	"strings"
)

// parseAmount validates an amount string and returns its value in cents.
// Valid: ^[0-9]{1,15}(\.[0-9]{1,2})?$ and value > 0.
func parseAmount(s string) (int64, bool) {
	idx := strings.IndexByte(s, '.')
	var ip, fp string
	if idx < 0 {
		ip = s
		fp = ""
	} else {
		ip = s[:idx]
		fp = s[idx+1:]
		if len(fp) < 1 || len(fp) > 2 {
			return 0, false
		}
		for i := 0; i < len(fp); i++ {
			if fp[i] < '0' || fp[i] > '9' {
				return 0, false
			}
		}
	}
	if len(ip) < 1 || len(ip) > 15 {
		return 0, false
	}
	for i := 0; i < len(ip); i++ {
		if ip[i] < '0' || ip[i] > '9' {
			return 0, false
		}
	}
	var whole int64
	for i := 0; i < len(ip); i++ {
		whole = whole*10 + int64(ip[i]-'0')
	}
	var frac int64
	if len(fp) == 1 {
		frac = int64(fp[0]-'0') * 10
	} else if len(fp) == 2 {
		frac = int64(fp[0]-'0')*10 + int64(fp[1]-'0')
	}
	cents := whole*100 + frac
	if cents <= 0 {
		return 0, false
	}
	return cents, true
}

func main() {
	reader := bufio.NewScanner(os.Stdin)
	reader.Buffer(make([]byte, 1<<20), 1<<20)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()

	balances := make(map[string]int64)

	for reader.Scan() {
		line := strings.TrimRight(reader.Text(), "\r")
		tokens := strings.Fields(line)
		if len(tokens) == 0 {
			continue
		}
		cmd := tokens[0]
		switch cmd {
		case "OPEN":
			if len(tokens) != 2 {
				out.WriteString("ERR bad command\n")
				continue
			}
			name := tokens[1]
			if _, ok := balances[name]; ok {
				out.WriteString("ERR account exists\n")
				continue
			}
			balances[name] = 0
			out.WriteString("OK\n")
		case "DEPOSIT":
			if len(tokens) != 3 {
				out.WriteString("ERR bad command\n")
				continue
			}
			name := tokens[1]
			amt, ok := parseAmount(tokens[2])
			if !ok {
				out.WriteString("ERR invalid amount\n")
				continue
			}
			if _, ex := balances[name]; !ex {
				out.WriteString("ERR no such account\n")
				continue
			}
			balances[name] += amt
			out.WriteString("OK\n")
		case "WITHDRAW":
			if len(tokens) != 3 {
				out.WriteString("ERR bad command\n")
				continue
			}
			name := tokens[1]
			amt, ok := parseAmount(tokens[2])
			if !ok {
				out.WriteString("ERR invalid amount\n")
				continue
			}
			bal, ex := balances[name]
			if !ex {
				out.WriteString("ERR no such account\n")
				continue
			}
			if amt > bal {
				out.WriteString("ERR insufficient funds\n")
				continue
			}
			balances[name] = bal - amt
			out.WriteString("OK\n")
		case "TRANSFER":
			if len(tokens) != 4 {
				out.WriteString("ERR bad command\n")
				continue
			}
			from := tokens[1]
			to := tokens[2]
			amt, ok := parseAmount(tokens[3])
			if !ok {
				out.WriteString("ERR invalid amount\n")
				continue
			}
			fb, ex := balances[from]
			if !ex {
				out.WriteString("ERR no such account\n")
				continue
			}
			if _, ex2 := balances[to]; !ex2 {
				out.WriteString("ERR no such account\n")
				continue
			}
			if from == to {
				out.WriteString("ERR same account\n")
				continue
			}
			if amt > fb {
				out.WriteString("ERR insufficient funds\n")
				continue
			}
			balances[from] = fb - amt
			balances[to] += amt
			out.WriteString("OK\n")
		default:
			out.WriteString("ERR bad command\n")
		}
	}

	names := make([]string, 0, len(balances))
	for n := range balances {
		names = append(names, n)
	}
	sort.Strings(names)
	out.WriteString("BALANCES\n")
	for _, n := range names {
		c := balances[n]
		fmt.Fprintf(out, "%s %d.%02d\n", n, c/100, c%100)
	}
}
```