**Approach.** Every date becomes a day number counted from 0001-01-01, which is day 0. Each query is then simple arithmetic on that number.

**Day numbering**
- The days before year `y` are `(y-1)*365 + (y-1)/4 - (y-1)/100 + (y-1)/400`.
- Converting a day number back to a date first estimates the year. It then corrects the estimate by a step or two, and walks through at most 12 months.
- The weekday is `n % 7`, with 0 meaning Monday, because day 0 is a Monday.

**Queries**
- **`add` / `diff`:** these are plain addition or subtraction on day numbers. The result is checked against the range 0 to the number for 9999-12-31.
- **`addmonths`:** the total month index is `Y*12 + (M-1) + N`. Floor division gives the target year and month. The day is clamped to the length of the target month, and the year must be 1–9999.
- **`isoweek`:** find the Thursday of the date's week. Its year is the ISO year, and its day of the year gives the week number.
- **`fromiso`:**
  - Valid weeks for a year are 52, or 53 when January 1 is a Thursday, or a Wednesday in a leap year.
  - The result is the Monday of the week holding January 4, plus `(w-1)*7 + (d-1)` days, then range-checked.
- **`nth`:**
  - For positive K, find the first matching weekday in the month and add `(K-1)*7`.
  - For negative K, find the last matching weekday and subtract `(|K|-1)*7`.
  - Print `NONE` if the result leaves the month.
- **`workdays`:**
  - A prefix count gives the Monday–Friday days in `[0, n)` as `(n/7)*5 + min(n%7, 5)`.
  - Subtract the stored weekday holidays that fall in the range.
  - Holidays go in a set, so a date is never counted twice. With at most 3000 lines, scanning the holiday list per query is cheap.

**Errors.** The argument count is checked first. Arguments are then validated left to right in the order the statement requires.

```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strings"
)

var mlen = []int{31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}

func isLeap(y int) bool { return y%4 == 0 && (y%100 != 0 || y%400 == 0) }
func monthLen(y, m int) int {
	if m == 2 && isLeap(y) {
		return 29
	}
	return mlen[m-1]
}
func daysBefore(y int) int {
	p := y - 1
	return p*365 + p/4 - p/100 + p/400
}
func toDays(y, m, d int) int {
	n := daysBefore(y)
	for i := 1; i < m; i++ {
		n += monthLen(y, i)
	}
	return n + d - 1
}
func fromDays(n int) (int, int, int) {
	y := n*400/146097 + 1
	for y > 1 && daysBefore(y) > n {
		y--
	}
	for daysBefore(y+1) <= n {
		y++
	}
	r := n - daysBefore(y)
	m := 1
	for r >= monthLen(y, m) {
		r -= monthLen(y, m)
		m++
	}
	return y, m, r + 1
}

var maxDay = daysBefore(10000) - 1

func isDig(c byte) bool { return c >= '0' && c <= '9' }
func num(s string) int {
	v := 0
	for i := 0; i < len(s); i++ {
		v = v*10 + int(s[i]-'0')
	}
	return v
}
func allDig(s string) bool {
	for i := 0; i < len(s); i++ {
		if !isDig(s[i]) {
			return false
		}
	}
	return true
}

func parseDate(s string) (int, bool) {
	if len(s) != 10 || s[4] != '-' || s[7] != '-' || !allDig(s[0:4]) || !allDig(s[5:7]) || !allDig(s[8:10]) {
		return 0, false
	}
	y, m, d := num(s[0:4]), num(s[5:7]), num(s[8:10])
	if y < 1 || m < 1 || m > 12 || d < 1 || d > monthLen(y, m) {
		return 0, false
	}
	return toDays(y, m, d), true
}

func parseMonth(s string) (int, int, bool) {
	if len(s) != 7 || s[4] != '-' || !allDig(s[0:4]) || !allDig(s[5:7]) {
		return 0, 0, false
	}
	y, m := num(s[0:4]), num(s[5:7])
	if y < 1 || m < 1 || m > 12 {
		return 0, 0, false
	}
	return y, m, true
}

func isoWeeks(y int) int {
	wd := daysBefore(y) % 7
	if wd == 3 || (wd == 2 && isLeap(y)) {
		return 53
	}
	return 52
}

func parseNum(s string) (int, bool) {
	neg := false
	if len(s) > 0 && s[0] == '-' {
		neg = true
		s = s[1:]
	}
	if len(s) < 1 || len(s) > 7 || !allDig(s) {
		return 0, false
	}
	v := num(s)
	if neg {
		v = -v
	}
	return v, true
}

func fmtDate(n int) string {
	y, m, d := fromDays(n)
	return fmt.Sprintf("%04d-%02d-%02d", y, m, d)
}

func floorDiv(a, b int) int {
	q := a / b
	if a%b != 0 && (a < 0) != (b < 0) {
		q--
	}
	return q
}

func wcount(n int) int { // weekdays in [0,n)
	r := n % 7
	if r > 5 {
		r = 5
	}
	return (n/7)*5 + r
}

var dayNames = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
var wdShort = map[string]int{"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
var argc = map[string]int{"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2, "isoweek": 1, "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	holSet := map[int]bool{}
	var hols []int
	const ID = "ERROR invalid date"
	const BN = "ERROR bad number"
	const OR = "ERROR out of range"
	for _, line := range strings.Split(string(data), "\n") {
		toks := strings.FieldsFunc(line, func(r rune) bool { return r == ' ' || r == '\t' })
		if len(toks) == 0 {
			continue
		}
		out := func() string {
			c, ok := argc[toks[0]]
			if !ok || c != len(toks)-1 {
				return "ERROR bad query"
			}
			a := toks[1:]
			switch toks[0] {
			case "valid":
				if _, ok := parseDate(a[0]); ok {
					return "YES"
				}
				return "NO"
			case "weekday":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				return dayNames[d%7]
			case "add":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				n, ok := parseNum(a[1])
				if !ok {
					return BN
				}
				r := d + n
				if r < 0 || r > maxDay {
					return OR
				}
				return fmtDate(r)
			case "diff":
				d1, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				d2, ok := parseDate(a[1])
				if !ok {
					return ID
				}
				return fmt.Sprint(d2 - d1)
			case "addmonths":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				n, ok := parseNum(a[1])
				if !ok {
					return BN
				}
				y, m, dd := fromDays(d)
				t := y*12 + (m - 1) + n
				ny := floorDiv(t, 12)
				nm := t - ny*12 + 1
				if ny < 1 || ny > 9999 {
					return OR
				}
				if dd > monthLen(ny, nm) {
					dd = monthLen(ny, nm)
				}
				return fmtDate(toDays(ny, nm, dd))
			case "isoweek":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				wd := d % 7
				t := d - wd + 3
				ty, _, _ := fromDays(t)
				doy := t - daysBefore(ty) + 1
				return fmt.Sprintf("%04d-W%02d-%d", ty, 1+(doy-1)/7, wd+1)
			case "fromiso":
				s := a[0]
				if len(s) != 10 || s[4] != '-' || s[5] != 'W' || s[8] != '-' || !allDig(s[0:4]) || !allDig(s[6:8]) || !isDig(s[9]) {
					return ID
				}
				y, wk, dd := num(s[0:4]), num(s[6:8]), num(s[9:10])
				if y < 1 || dd < 1 || dd > 7 || wk < 1 || wk > isoWeeks(y) {
					return ID
				}
				j4 := daysBefore(y) + 3
				mon := j4 - j4%7
				r := mon + (wk-1)*7 + dd - 1
				if r < 0 || r > maxDay {
					return OR
				}
				return fmtDate(r)
			case "nth":
				k := 0
				switch a[0] {
				case "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5":
					k, _ = parseNum(a[0])
				default:
					return BN
				}
				tw, ok := wdShort[a[1]]
				if !ok {
					return "ERROR bad weekday"
				}
				y, m, ok := parseMonth(a[2])
				if !ok {
					return ID
				}
				first := toDays(y, m, 1)
				last := first + monthLen(y, m) - 1
				if k > 0 {
					fo := first + (tw-first%7+7)%7
					r := fo + (k-1)*7
					if r > last {
						return "NONE"
					}
					return fmtDate(r)
				}
				lo := last - (last%7-tw+7)%7
				r := lo - (-k-1)*7
				if r < first {
					return "NONE"
				}
				return fmtDate(r)
			case "workdays":
				d1, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				d2, ok := parseDate(a[1])
				if !ok {
					return ID
				}
				if d1 > d2 {
					d1, d2 = d2, d1
				}
				cnt := wcount(d2+1) - wcount(d1)
				for _, h := range hols {
					if h >= d1 && h <= d2 {
						cnt--
					}
				}
				return fmt.Sprint(cnt)
			case "holiday":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				if !holSet[d] {
					holSet[d] = true
					if d%7 < 5 {
						hols = append(hols, d)
					}
				}
				return "OK"
			}
			return "ERROR bad query"
		}()
		w.WriteString(out)
		w.WriteByte('\n')
	}
}
```