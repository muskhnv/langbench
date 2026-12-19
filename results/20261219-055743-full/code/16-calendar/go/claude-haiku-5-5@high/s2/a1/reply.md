```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strings"
)

var daysInMonth = [12]int{31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}

const maxOrd = 3652058

var fullNames = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
var shortNames = []string{"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}

var specs = map[string]string{
	"valid":     "A",
	"weekday":   "D",
	"add":       "DN",
	"diff":      "DD",
	"addmonths": "DN",
	"isoweek":   "D",
	"fromiso":   "W",
	"nth":       "KSM",
	"workdays":  "DD",
	"holiday":   "D",
}

func isLeap(y int) bool {
	return y%4 == 0 && (y%100 != 0 || y%400 == 0)
}

func monthLen(y, m int) int {
	if m == 2 && isLeap(y) {
		return 29
	}
	return daysInMonth[m-1]
}

// ordinal of January 1 of year y (0-based, 0 = 0001-01-01)
func daysBefore(y int) int {
	p := y - 1
	return p*365 + p/4 - p/100 + p/400
}

func dayOrd(y, m, d int) int {
	o := daysBefore(y)
	for i := 1; i < m; i++ {
		o += monthLen(y, i)
	}
	return o + d - 1
}

func ymd(o int) (int, int, int) {
	y := o*400/146097 + 1
	if y < 1 {
		y = 1
	}
	for y < 9999 && daysBefore(y+1) <= o {
		y++
	}
	for y > 1 && daysBefore(y) > o {
		y--
	}
	rem := o - daysBefore(y)
	m := 1
	for {
		ml := monthLen(y, m)
		if rem < ml {
			break
		}
		rem -= ml
		m++
	}
	return y, m, rem + 1
}

func fmtOrd(o int) string {
	y, m, d := ymd(o)
	return fmt.Sprintf("%04d-%02d-%02d", y, m, d)
}

func digits(s string) (int, bool) {
	if len(s) == 0 {
		return 0, false
	}
	v := 0
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < '0' || c > '9' {
			return 0, false
		}
		v = v*10 + int(c-'0')
	}
	return v, true
}

func parseDateYMD(s string) (int, int, int, bool) {
	if len(s) != 10 || s[4] != '-' || s[7] != '-' {
		return 0, 0, 0, false
	}
	y, ok1 := digits(s[0:4])
	m, ok2 := digits(s[5:7])
	d, ok3 := digits(s[8:10])
	if !ok1 || !ok2 || !ok3 {
		return 0, 0, 0, false
	}
	if y < 1 || y > 9999 || m < 1 || m > 12 || d < 1 || d > monthLen(y, m) {
		return 0, 0, 0, false
	}
	return y, m, d, true
}

func parseMonth(s string) (int, int, bool) {
	if len(s) != 7 || s[4] != '-' {
		return 0, 0, false
	}
	y, ok1 := digits(s[0:4])
	m, ok2 := digits(s[5:7])
	if !ok1 || !ok2 {
		return 0, 0, false
	}
	if y < 1 || y > 9999 || m < 1 || m > 12 {
		return 0, 0, false
	}
	return y, m, true
}

func numWeeks(y int) int {
	jan1 := daysBefore(y) % 7
	if jan1 == 3 || (isLeap(y) && jan1 == 2) {
		return 53
	}
	return 52
}

func parseWeek(s string) (int, int, int, bool) {
	if len(s) != 10 || s[4] != '-' || s[5] != 'W' || s[8] != '-' {
		return 0, 0, 0, false
	}
	y, ok1 := digits(s[0:4])
	w, ok2 := digits(s[6:8])
	d, ok3 := digits(s[9:10])
	if !ok1 || !ok2 || !ok3 {
		return 0, 0, 0, false
	}
	if y < 1 || y > 9999 || d < 1 || d > 7 || w < 1 || w > numWeeks(y) {
		return 0, 0, 0, false
	}
	return y, w, d, true
}

func parseNum(s string) (int, bool) {
	neg := false
	if len(s) > 0 && s[0] == '-' {
		neg = true
		s = s[1:]
	}
	if len(s) < 1 || len(s) > 7 {
		return 0, false
	}
	v, ok := digits(s)
	if !ok {
		return 0, false
	}
	if neg {
		v = -v
	}
	return v, true
}

func parseCount(s string) (int, bool) {
	switch s {
	case "1":
		return 1, true
	case "2":
		return 2, true
	case "3":
		return 3, true
	case "4":
		return 4, true
	case "5":
		return 5, true
	case "-1":
		return -1, true
	case "-2":
		return -2, true
	case "-3":
		return -3, true
	case "-4":
		return -4, true
	case "-5":
		return -5, true
	}
	return 0, false
}

func parseWD(s string) (int, bool) {
	for i, n := range shortNames {
		if n == s {
			return i, true
		}
	}
	return 0, false
}

// returns ISO year, week, weekday(1..7)
func isoWeek(o int) (int, int, int) {
	w := o % 7
	t := o - w + 3
	Y, _, _ := ymd(t)
	doy := t - daysBefore(Y)
	W := 1 + doy/7
	return Y, W, w + 1
}

func checkArgs(kinds string, args []string) string {
	for i := 0; i < len(kinds); i++ {
		s := args[i]
		switch kinds[i] {
		case 'A':
		case 'D':
			if _, _, _, ok := parseDateYMD(s); !ok {
				return "ERROR invalid date"
			}
		case 'M':
			if _, _, ok := parseMonth(s); !ok {
				return "ERROR invalid date"
			}
		case 'W':
			if _, _, _, ok := parseWeek(s); !ok {
				return "ERROR invalid date"
			}
		case 'N':
			if _, ok := parseNum(s); !ok {
				return "ERROR bad number"
			}
		case 'K':
			if _, ok := parseCount(s); !ok {
				return "ERROR bad number"
			}
		case 'S':
			if _, ok := parseWD(s); !ok {
				return "ERROR bad weekday"
			}
		}
	}
	return ""
}

func prefixWeekdays(n int) int {
	r := n % 7
	if r > 5 {
		r = 5
	}
	return (n/7)*5 + r
}

func process(f []string, holidays map[int]bool) string {
	cmd := f[0]
	args := f[1:]
	kinds, ok := specs[cmd]
	if !ok || len(kinds) != len(args) {
		return "ERROR bad query"
	}
	if e := checkArgs(kinds, args); e != "" {
		return e
	}
	ordOf := func(s string) int {
		y, m, d, _ := parseDateYMD(s)
		return dayOrd(y, m, d)
	}
	switch cmd {
	case "valid":
		if _, _, _, ok := parseDateYMD(args[0]); ok {
			return "YES"
		}
		return "NO"
	case "weekday":
		o := ordOf(args[0])
		return fullNames[o%7]
	case "add":
		o := ordOf(args[0])
		n, _ := parseNum(args[1])
		r := o + n
		if r < 0 || r > maxOrd {
			return "ERROR out of range"
		}
		return fmtOrd(r)
	case "diff":
		o1 := ordOf(args[0])
		o2 := ordOf(args[1])
		return fmt.Sprintf("%d", o2-o1)
	case "addmonths":
		y, m, d, _ := parseDateYMD(args[0])
		n, _ := parseNum(args[1])
		total := y*12 + (m - 1) + n
		q := total / 12
		if total%12 < 0 {
			q--
		}
		ny := q
		nm := total - q*12 + 1
		if ny < 1 || ny > 9999 {
			return "ERROR out of range"
		}
		dd := d
		ml := monthLen(ny, nm)
		if dd > ml {
			dd = ml
		}
		return fmt.Sprintf("%04d-%02d-%02d", ny, nm, dd)
	case "isoweek":
		o := ordOf(args[0])
		Y, W, D := isoWeek(o)
		return fmt.Sprintf("%04d-W%02d-%d", Y, W, D)
	case "fromiso":
		y, w, d, _ := parseWeek(args[0])
		j4 := daysBefore(y) + 3
		mon1 := j4 - j4%7
		t := mon1 + (w-1)*7 + (d - 1)
		if t < 0 || t > maxOrd {
			return "ERROR out of range"
		}
		return fmtOrd(t)
	case "nth":
		k, _ := parseCount(args[0])
		wd, _ := parseWD(args[1])
		y, m, _ := parseMonth(args[2])
		L := monthLen(y, m)
		first := dayOrd(y, m, 1)
		w1 := first % 7
		if k > 0 {
			off := (wd - w1 + 7) % 7
			day := 1 + off + 7*(k-1)
			if day > L {
				return "NONE"
			}
			return fmt.Sprintf("%04d-%02d-%02d", y, m, day)
		}
		kk := -k
		last := dayOrd(y, m, L)
		wl := last % 7
		off := (wl - wd + 7) % 7
		day := L - off - 7*(kk-1)
		if day < 1 {
			return "NONE"
		}
		return fmt.Sprintf("%04d-%02d-%02d", y, m, day)
	case "workdays":
		o1 := ordOf(args[0])
		o2 := ordOf(args[1])
		if o1 > o2 {
			o1, o2 = o2, o1
		}
		cnt := prefixWeekdays(o2+1) - prefixWeekdays(o1)
		for h := range holidays {
			if h >= o1 && h <= o2 && h%7 < 5 {
				cnt--
			}
		}
		return fmt.Sprintf("%d", cnt)
	case "holiday":
		o := ordOf(args[0])
		holidays[o] = true
		return "OK"
	}
	return "ERROR bad query"
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	holidays := map[int]bool{}
	for _, line := range strings.Split(string(data), "\n") {
		f := strings.Fields(line)
		if len(f) == 0 {
			continue
		}
		fmt.Fprintln(w, process(f, holidays))
	}
}
```