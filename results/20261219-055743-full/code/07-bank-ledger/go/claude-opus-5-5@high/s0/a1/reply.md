Balances are stored as integer cents in an `int64`. The largest balance, just under 10^17 cents, fits comfortably, so no floating point is needed.

- **Parsing lines:** each line is split on spaces and tabs. A stray `\r` is also treated as a separator, which handles Windows line endings. Lines with no tokens are skipped without output.
- **Checking amounts:** each amount is checked character by character against the `1–15 digits, optional . plus 1–2 digits` pattern. It is converted straight to cents, and zero is rejected.
- **Error order:** checks run in the order the task specifies: bad command, existing account on `OPEN`, invalid amount, missing account (`<from>` before `<to>`), same account, insufficient funds.
- **Final output:** after the last line, account names are sorted by byte order. Each balance prints as `cents/100` and `cents%100` padded to two digits.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
)

func parseAmount(s string) (int64, bool) {
	dot := strings.IndexByte(s, '.')
	ip := s
	fp := ""
	hasDot := false
	if dot >= 0 {
		ip = s[:dot]
		fp = s[dot+1:]
		hasDot = true
	}
	if len(ip) < 1 || len(ip) > 15 {
		return 0, false
	}
	for i := 0; i < len(ip); i++ {
		if ip[i] < '0' || ip[i] > '9' {
			return 0, false
		}
	}
	if hasDot {
		if len(fp) < 1 || len(fp) > 2 {
			return 0, false
		}
		for i := 0; i < len(fp); i++ {
			if fp[i] < '0' || fp[i] > '9' {
				return 0, false
			}
		}
	}
	var v int64
	for i := 0; i < len(ip); i++ {
		v = v*10 + int64(ip[i]-'0')
	}
	v *= 100
	if len(fp) == 1 {
		v += int64(fp[0]-'0') * 10
	} else if len(fp) == 2 {
		v += int64(fp[0]-'0')*10 + int64(fp[1]-'0')
	}
	if v <= 0 {
		return 0, false
	}
	return v, true
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	acc := map[string]int64{}
	lines := strings.Split(string(data), "\n")
	sep := func(r rune) bool { return r == ' ' || r == '\t' || r == '\r' }
	for _, line := range lines {
		t := strings.FieldsFunc(line, sep)
		if len(t) == 0 {
			continue
		}
		res := "OK"
		switch {
		case t[0] == "OPEN" && len(t) == 2:
			if _, ok := acc[t[1]]; ok {
				res = "ERR account exists"
			} else {
				acc[t[1]] = 0
			}
		case (t[0] == "DEPOSIT" || t[0] == "WITHDRAW") && len(t) == 3:
			a, ok := parseAmount(t[2])
			if !ok {
				res = "ERR invalid amount"
				break
			}
			b, ex := acc[t[1]]
			if !ex {
				res = "ERR no such account"
				break
			}
			if t[0] == "DEPOSIT" {
				acc[t[1]] = b + a
			} else {
				if a > b {
					res = "ERR insufficient funds"
				} else {
					acc[t[1]] = b - a
				}
			}
		case t[0] == "TRANSFER" && len(t) == 4:
			a, ok := parseAmount(t[3])
			if !ok {
				res = "ERR invalid amount"
				break
			}
			bf, ex := acc[t[1]]
			if !ex {
				res = "ERR no such account"
				break
			}
			bt, ex2 := acc[t[2]]
			if !ex2 {
				res = "ERR no such account"
				break
			}
			if t[1] == t[2] {
				res = "ERR same account"
				break
			}
			if a > bf {
				res = "ERR insufficient funds"
				break
			}
			acc[t[1]] = bf - a
			acc[t[2]] = bt + a
		default:
			res = "ERR bad command"
		}
		w.WriteString(res)
		w.WriteByte('\n')
	}
	w.WriteString("BALANCES\n")
	names := make([]string, 0, len(acc))
	for k := range acc {
		names = append(names, k)
	}
	sort.Strings(names)
	for _, n := range names {
		b := acc[n]
		w.WriteString(n)
		w.WriteByte(' ')
		w.WriteString(strconv.FormatInt(b/100, 10))
		w.WriteByte('.')
		c := b % 100
		w.WriteByte(byte('0' + c/10))
		w.WriteByte(byte('0' + c%10))
		w.WriteByte('\n')
	}
}
```