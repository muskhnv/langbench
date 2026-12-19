package main

import (
	"bufio"
	"fmt"
	"os"
	"sort"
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
	total := v*100 + f
	if total <= 0 {
		return 0, false
	}
	return total, true
}

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	acc := map[string]int64{}
	sep := func(r rune) bool {
		return r == ' ' || r == '\t' || r == '\r' || r == '\v' || r == '\f' || r == '\n'
	}
	for {
		line, err := reader.ReadString('\n')
		if len(line) > 0 {
			t := strings.FieldsFunc(line, sep)
			if len(t) > 0 {
				w.WriteString(process(t, acc))
				w.WriteByte('\n')
			}
		}
		if err != nil {
			break
		}
	}
	names := make([]string, 0, len(acc))
	for k := range acc {
		names = append(names, k)
	}
	sort.Strings(names)
	w.WriteString("BALANCES\n")
	for _, n := range names {
		b := acc[n]
		fmt.Fprintf(w, "%s %d.%02d\n", n, b/100, b%100)
	}
}

func process(t []string, acc map[string]int64) string {
	switch t[0] {
	case "OPEN":
		if len(t) != 2 {
			return "ERR bad command"
		}
		if _, ok := acc[t[1]]; ok {
			return "ERR account exists"
		}
		acc[t[1]] = 0
		return "OK"
	case "DEPOSIT", "WITHDRAW":
		if len(t) != 3 {
			return "ERR bad command"
		}
		a, ok := parseAmount(t[2])
		if !ok {
			return "ERR invalid amount"
		}
		b, ok := acc[t[1]]
		if !ok {
			return "ERR no such account"
		}
		if t[0] == "DEPOSIT" {
			acc[t[1]] = b + a
		} else {
			if a > b {
				return "ERR insufficient funds"
			}
			acc[t[1]] = b - a
		}
		return "OK"
	case "TRANSFER":
		if len(t) != 4 {
			return "ERR bad command"
		}
		a, ok := parseAmount(t[3])
		if !ok {
			return "ERR invalid amount"
		}
		fb, ok := acc[t[1]]
		if !ok {
			return "ERR no such account"
		}
		if _, ok := acc[t[2]]; !ok {
			return "ERR no such account"
		}
		if t[1] == t[2] {
			return "ERR same account"
		}
		if a > fb {
			return "ERR insufficient funds"
		}
		acc[t[1]] = fb - a
		acc[t[2]] += a
		return "OK"
	}
	return "ERR bad command"
}
