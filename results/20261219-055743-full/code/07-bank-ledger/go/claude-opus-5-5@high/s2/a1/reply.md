Approach: keep every balance as an integer number of cents, so no floating point is involved.

- **Reading input:** read line by line with a large buffer. Split each line on spaces, tabs and `\r`, so Windows line endings don't corrupt names. Lines with no tokens are skipped.
- **Check order:** the checks run in the order the statement gives:
  1. command name and token count (`OPEN` takes 2 tokens, `DEPOSIT`/`WITHDRAW` take 3, `TRANSFER` takes 4);
  2. `OPEN` of an existing account;
  3. amount validity;
  4. account existence (`from`, then `to`);
  5. transfer to the same account;
  6. sufficient funds.
- **Amount parsing:**
  - The integer part must be 1–15 digits.
  - It may be followed by `.` and 1–2 digits.
  - The value is converted to cents (a single fractional digit is multiplied by 10) and must be greater than zero.
  - The largest amount is about 10^17 cents, which fits in an `int64`.
- **Final report:** sort account names by byte order and print each balance as `cents/100` and `cents%100`, with the latter zero-padded to two digits.

```go
package main

import (
	"bufio"
	"os"
	"sort"
	"strconv"
	"strings"
)

func parseAmount(s string) (int64, bool) {
	ip := s
	fp := ""
	if i := strings.IndexByte(s, '.'); i >= 0 {
		ip = s[:i]
		fp = s[i+1:]
		if len(fp) < 1 || len(fp) > 2 {
			return 0, false
		}
	}
	if len(ip) < 1 || len(ip) > 15 {
		return 0, false
	}
	var v int64
	for i := 0; i < len(ip); i++ {
		c := ip[i]
		if c < '0' || c > '9' {
			return 0, false
		}
		v = v*10 + int64(c-'0')
	}
	var f int64
	for i := 0; i < len(fp); i++ {
		c := fp[i]
		if c < '0' || c > '9' {
			return 0, false
		}
		f = f*10 + int64(c-'0')
	}
	if len(fp) == 1 {
		f *= 10
	}
	v = v*100 + f
	if v <= 0 {
		return 0, false
	}
	return v, true
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<26)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	acc := map[string]int64{}
	sep := func(r rune) bool { return r == ' ' || r == '\t' || r == '\r' || r == '\n' || r == '\v' || r == '\f' }
	for sc.Scan() {
		t := strings.FieldsFunc(sc.Text(), sep)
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
			bf, ex1 := acc[t[1]]
			if !ex1 {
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