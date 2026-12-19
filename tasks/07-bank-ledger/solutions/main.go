package main

import (
	"bufio"
	"io"
	"os"
	"slices"
	"strconv"
	"strings"
)

var arity = map[string]int{"OPEN": 2, "DEPOSIT": 3, "WITHDRAW": 3, "TRANSFER": 4}

func isBlank(r rune) bool { return r == ' ' || r == '\t' }

// cents parses a money amount matching ^[0-9]{1,15}(\.[0-9]{1,2})?$ and returns it
// in cents; ok is false if the token is malformed or not greater than zero.
func cents(tok string) (int64, bool) {
	whole, frac, hasDot := strings.Cut(tok, ".")
	if len(whole) < 1 || len(whole) > 15 || (hasDot && (len(frac) < 1 || len(frac) > 2)) {
		return 0, false
	}
	var c int64
	for i := 0; i < len(whole); i++ {
		if whole[i] < '0' || whole[i] > '9' {
			return 0, false
		}
		c = c*10 + int64(whole[i]-'0')
	}
	frac += "00"[len(frac):] // pad to exactly two digits
	for i := 0; i < 2; i++ {
		if frac[i] < '0' || frac[i] > '9' {
			return 0, false
		}
		c = c*10 + int64(frac[i]-'0')
	}
	return c, c > 0
}

func run(parts []string, acc map[string]int64) string {
	cmd := parts[0]
	if want, ok := arity[cmd]; !ok || len(parts) != want {
		return "ERR bad command"
	}
	if cmd == "OPEN" {
		if _, ok := acc[parts[1]]; ok {
			return "ERR account exists"
		}
		acc[parts[1]] = 0
		return "OK"
	}
	amt, ok := cents(parts[len(parts)-1])
	if !ok {
		return "ERR invalid amount"
	}
	names := parts[1 : len(parts)-1]
	for _, n := range names {
		if _, ok := acc[n]; !ok {
			return "ERR no such account"
		}
	}
	if cmd == "DEPOSIT" {
		acc[names[0]] += amt
		return "OK"
	}
	if cmd == "TRANSFER" && names[0] == names[1] {
		return "ERR same account"
	}
	if acc[names[0]] < amt {
		return "ERR insufficient funds"
	}
	acc[names[0]] -= amt
	if cmd == "TRANSFER" {
		acc[names[1]] += amt
	}
	return "OK"
}

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()

	acc := make(map[string]int64)
	for line := range strings.SplitSeq(string(data), "\n") {
		parts := strings.FieldsFunc(line, isBlank)
		if len(parts) == 0 {
			continue // blank line
		}
		out.WriteString(run(parts, acc))
		out.WriteByte('\n')
	}

	out.WriteString("BALANCES\n")
	names := make([]string, 0, len(acc))
	for n := range acc {
		names = append(names, n)
	}
	slices.Sort(names) // Go string comparison is byte order
	for _, n := range names {
		c := acc[n]
		out.WriteString(n)
		out.WriteByte(' ')
		out.WriteString(strconv.FormatInt(c/100, 10))
		out.WriteByte('.')
		out.WriteByte(byte('0' + c%100/10))
		out.WriteByte(byte('0' + c%10))
		out.WriteByte('\n')
	}
}
