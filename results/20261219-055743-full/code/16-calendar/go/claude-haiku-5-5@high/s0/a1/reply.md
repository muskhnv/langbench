```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
	"strings"
)

var holidays = map[int]bool{}

var dayNames = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
var wdCodes = []string{"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
var countCodes = []string{"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"}
var countVals = []int{1, 2, 3, 4, 5, -1, -2, -3, -4, -5}

const lastOrd = 3652058 // ordinal of 9999-12-31

const errBad = "ERROR bad query"
const errDate = "ERROR invalid date"
const errNum = "ERROR bad number"
const errWd = "ERROR bad weekday"
const errRange = "ERROR out of range"

func isLeap(y int) bool { return y%4 == 0 && (y%100 != 0 || y%400 == 0) }

func monthLen(y, m int) int {
	switch m {
	case 2:
		if isLeap(y) {
			return 29
		}
		return 28
	case 4, 6, 9, 11:
		return 30
	}
	return 31
}

func daysBefore(y int) int {
	p := y - 1
	return p*365 + p/4 - p/100 + p/400
}

func yearOf(n int) int {
	y := n*400/146097 + 1
	for daysBefore(y+1) <= n {
		y++
	}
	for daysBefore(y) > n {
		y--
	}
	return y
}

func ordOf(y, m, d int) int {
	o := daysBefore(y)
	for i := 1; i < m; i++ {
		o += monthLen(y, i)
	}
	return o + d - 1
}

func ymdOf(n int) (int, int, int) {
	y := yearOf(n)
	rem := n - daysBefore(y)
	m := 1
	for rem >= monthLen(y, m) {
		rem -= monthLen(y, m)
		m++
	}
	return y, m, rem + 1
}

func isDigits(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

func atoi(s string) int {
	v := 0
	for i := 0; i < len(s); i++ {
		v = v*10 + int(s[i]-'0')
	}
	return v
}

func numWeeks(y int) int {
	jan1 := daysBefore(y) % 7 // 0 = Monday
	if jan1 == 3 {
		return 53
	}
	if isLeap(y) && jan1 == 2 {
		return 53
	}
	return 52
}

func parseDate(s string) (int, bool) {
	if len(s) != 10 || s[4] != '-' || s[7] != '-' {
		return 0, false
	}
	if !isDigits(s[0:4]) || !isDigits(s[5:7]) || !isDigits(s[8:10]) {
		return 0, false
	}
	y := atoi(s[0:4])
	m := atoi(s[5:7])
	d := atoi(s[8:10])
	if y < 1 || m < 1 || m > 12 {
		return 0, false
	}
	if d < 1 || d > monthLen(y, m) {
		return 0, false
	}
	return ordOf(y, m, d), true
}

func parseMonth(s string) (int, int, bool) {
	if len(s) != 7 || s[4] != '-' {
		return 0, 0, false
	}
	if !isDigits(s[0:4]) || !isDigits(s[5:7]) {
		return 0, 0, false
	}
	y := atoi(s[0:4])
	m := atoi(s[5:7])
	if y < 1 || m < 1 || m > 12 {
		return 0, 0, false
	}
	return y, m, true
}

func parseWeek(s string) (int, int, int, bool) {
	if len(s) != 10 || s[4] != '-' || s[5] != 'W' || s[8] != '-' {
		return 0, 0, 0, false
	}
	if !isDigits(s[0:4]) || !isDigits(s[6:8]) || !isDigits(s[9:10]) {
		return 0, 0, 0, false
	}
	y := atoi(s[0:4])
	w := atoi(s[6:8])
	d := atoi(s[9:10])
	if y < 1 || y > 9999 {
		return 0, 0, 0, false
	}
	if w < 1 || w > numWeeks(y) {
		return 0, 0, 0, false
	}
	if d < 1 || d > 7 {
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
	if len(s) < 1 || len(s) > 7 || !isDigits(s) {
		return 0, false
	}
	v := atoi(s)
	if neg {
		v = -v
	}
	return v, true
}

func parseCount(s string) (int, bool) {
	for i, c := range countCodes {
		if s == c {
			return countVals[i], true
		}
	}
	return 0, false
}

func parseWd(s string) (int, bool) {
	for i, c := range wdCodes {
		if s == c {
			return i, true
		}
	}
	return 0, false
}

// isoWeek returns the ISO week date string of ordinal n.
func isoWeek(n int) string {
	wd := n % 7
	t := n - wd + 3
	y := yearOf(t)
	doy0 := t - daysBefore(y)
	week := doy0/7 + 1
	return fmt.Sprintf("%04d-W%02d-%d", y, week, wd+1)
}

// weekdaysBefore counts weekdays among the first c days (ordinals 0..c-1).
func weekdaysBefore(c int) int {
	r := c % 7
	if r > 5 {
		r = 5
	}
	return (c/7)*5 + r
}

func process(cmd string, a []string) string {
	switch cmd {
	case "valid":
		if len(a) != 1 {
			return errBad
		}
		if _, ok := parseDate(a[0]); ok {
			return "YES"
		}
		return "NO"

	case "weekday":
		if len(a) != 1 {
			return errBad
		}
		o, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		return dayNames[o%7]

	case "add":
		if len(a) != 2 {
			return errBad
		}
		o, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		n, ok := parseNum(a[1])
		if !ok {
			return errNum
		}
		r := o + n
		if r < 0 || r > lastOrd {
			return errRange
		}
		y, m, d := ymdOf(r)
		return fmt.Sprintf("%04d-%02d-%02d", y, m, d)

	case "diff":
		if len(a) != 2 {
			return errBad
		}
		o1, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		o2, ok := parseDate(a[1])
		if !ok {
			return errDate
		}
		return strconv.Itoa(o2 - o1)

	case "addmonths":
		if len(a) != 2 {
			return errBad
		}
		o, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		n, ok := parseNum(a[1])
		if !ok {
			return errNum
		}
		y, m, d := ymdOf(o)
		total := y*12 + (m - 1) + n
		ty := total / 12
		tm := total % 12
		if tm < 0 {
			tm += 12
			ty--
		}
		if ty < 1 || ty > 9999 {
			return errRange
		}
		nm := tm + 1
		if d > monthLen(ty, nm) {
			d = monthLen(ty, nm)
		}
		return fmt.Sprintf("%04d-%02d-%02d", ty, nm, d)

	case "isoweek":
		if len(a) != 1 {
			return errBad
		}
		o, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		return isoWeek(o)

	case "fromiso":
		if len(a) != 1 {
			return errBad
		}
		y, w, d, ok := parseWeek(a[0])
		if !ok {
			return errDate
		}
		base := daysBefore(y) + 3
		wj := base % 7
		mon := base - wj
		o := mon + (w-1)*7 + (d - 1)
		if o < 0 || o > lastOrd {
			return errRange
		}
		yy, mm, dd := ymdOf(o)
		return fmt.Sprintf("%04d-%02d-%02d", yy, mm, dd)

	case "nth":
		if len(a) != 3 {
			return errBad
		}
		k, ok := parseCount(a[0])
		if !ok {
			return errNum
		}
		t, ok := parseWd(a[1])
		if !ok {
			return errWd
		}
		y, m, ok := parseMonth(a[2])
		if !ok {
			return errDate
		}
		f := ordOf(y, m, 1)
		L := f + monthLen(y, m) - 1
		wf := f % 7
		wl := L % 7
		if k > 0 {
			first := f + ((t-wf)%7+7)%7
			date := first + 7*(k-1)
			if date <= L {
				yy, mm, dd := ymdOf(date)
				return fmt.Sprintf("%04d-%02d-%02d", yy, mm, dd)
			}
			return "NONE"
		}
		kk := -k
		last := L - ((wl-t)%7+7)%7
		date := last - 7*(kk-1)
		if date >= f {
			yy, mm, dd := ymdOf(date)
			return fmt.Sprintf("%04d-%02d-%02d", yy, mm, dd)
		}
		return "NONE"

	case "workdays":
		if len(a) != 2 {
			return errBad
		}
		o1, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		o2, ok := parseDate(a[1])
		if !ok {
			return errDate
		}
		lo, hi := o1, o2
		if lo > hi {
			lo, hi = hi, lo
		}
		cnt := weekdaysBefore(hi+1) - weekdaysBefore(lo)
		for h := range holidays {
			if h >= lo && h <= hi && h%7 < 5 {
				cnt--
			}
		}
		return strconv.Itoa(cnt)

	case "holiday":
		if len(a) != 1 {
			return errBad
		}
		o, ok := parseDate(a[0])
		if !ok {
			return errDate
		}
		holidays[o] = true
		return "OK"
	}
	return errBad
}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for sc.Scan() {
		f := strings.FieldsFunc(sc.Text(), func(r rune) bool {
			return r == ' ' || r == '\t' || r == '\r'
		})
		if len(f) == 0 {
			continue
		}
		fmt.Fprintln(w, process(f[0], f[1:]))
	}
}
```