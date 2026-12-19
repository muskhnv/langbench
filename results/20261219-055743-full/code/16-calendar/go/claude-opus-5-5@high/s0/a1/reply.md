Dates are mapped to a day number, with 0001-01-01 as day 0. Every query then becomes simple integer arithmetic.

**Day numbers and weekdays.** The days before year `y` are `365·(y−1) + (y−1)/4 − (y−1)/100 + (y−1)/400`. Day 0 is a Monday, so the weekday is `day % 7`, with 0 meaning Monday. The last supported date, 9999-12-31, is day 3652058, and every result date is checked against `[0, 3652058]`.

**Day number back to a date.** Estimate the year as `d·400/146097 + 1`. Correct it by at most a step or two in either direction, then walk the twelve months.

**`addmonths`.** Compute `y·12 + (m−1) + N` and split it with floor division, because the total can be negative. Reject the target year if it falls outside 0001–9999. Otherwise clamp the day to the length of the target month.

**`isoweek`.** Take the Thursday of the date's Monday-to-Sunday week, `T = d − wd + 3`. Its calendar year is the ISO year, and `1 + (dayOfYear − 1)/7` is the week number.

**`fromiso`.** First check the week number against that year's week count. A year has 53 weeks if January 1 is a Thursday, or if it is a leap year and January 1 is a Wednesday. Week 1 starts on the Monday of the week containing January 4. Add `7·(w−1) + (d−1)` and range-check the result.

**`nth`.** For a positive K, find the first matching weekday in the month and step forward by weeks. For a negative K, start from the last matching weekday and step back. Print `NONE` if the result leaves the month.

**`workdays`.** Weekdays in days `0..n−1` are `5·(n/7) + min(n%7, 5)`, since day 0 is a Monday, so the count over a range is a difference of two such values. Holidays are kept in a set holding only weekday dates. Each query subtracts those inside the range; at most 3000 holidays per query is cheap.

**Errors.**
- The argument count is checked per command first.
- Arguments are then validated left to right. For `nth` that is K, then the weekday name, then the month.
- Lines are split on spaces and tabs only, and blank lines produce no output.

```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"
)

const maxDay = 3652058

var mlen = []int{31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}

func leap(y int) bool { return y%4 == 0 && (y%100 != 0 || y%400 == 0) }
func monthLen(y, m int) int {
	if m == 2 && leap(y) {
		return 29
	}
	return mlen[m-1]
}
func daysBefore(y int) int {
	p := y - 1
	return p*365 + p/4 - p/100 + p/400
}
func toDay(y, m, d int) int {
	r := daysBefore(y)
	for i := 1; i < m; i++ {
		r += monthLen(y, i)
	}
	return r + d - 1
}
func fromDay(n int) (int, int, int) {
	y := n*400/146097 + 1
	for daysBefore(y+1) <= n {
		y++
	}
	for daysBefore(y) > n {
		y--
	}
	r := n - daysBefore(y)
	m := 1
	for r >= monthLen(y, m) {
		r -= monthLen(y, m)
		m++
	}
	return y, m, r + 1
}
func fmtDay(n int) string {
	y, m, d := fromDay(n)
	return fmt.Sprintf("%04d-%02d-%02d", y, m, d)
}
func isDig(c byte) bool { return c >= '0' && c <= '9' }
func atoi(s string) int {
	r := 0
	for i := 0; i < len(s); i++ {
		r = r*10 + int(s[i]-'0')
	}
	return r
}
func parseDate(s string) (int, bool) {
	if len(s) != 10 || s[4] != '-' || s[7] != '-' {
		return 0, false
	}
	for _, i := range []int{0, 1, 2, 3, 5, 6, 8, 9} {
		if !isDig(s[i]) {
			return 0, false
		}
	}
	y, m, d := atoi(s[0:4]), atoi(s[5:7]), atoi(s[8:10])
	if y < 1 || m < 1 || m > 12 || d < 1 || d > monthLen(y, m) {
		return 0, false
	}
	return toDay(y, m, d), true
}
func parseMonth(s string) (int, int, bool) {
	if len(s) != 7 || s[4] != '-' {
		return 0, 0, false
	}
	for _, i := range []int{0, 1, 2, 3, 5, 6} {
		if !isDig(s[i]) {
			return 0, 0, false
		}
	}
	y, m := atoi(s[0:4]), atoi(s[5:7])
	if y < 1 || m < 1 || m > 12 {
		return 0, 0, false
	}
	return y, m, true
}
func isoWeeks(y int) int {
	j := daysBefore(y) % 7 // 0=Mon
	if j == 3 || (leap(y) && j == 2) {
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
	if len(s) < 1 || len(s) > 7 {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if !isDig(s[i]) {
			return 0, false
		}
	}
	v := atoi(s)
	if neg {
		v = -v
	}
	return v, true
}
func floorDiv(a, b int) int {
	q := a / b
	if (a%b != 0) && ((a < 0) != (b < 0)) {
		q--
	}
	return q
}
func wdCount(n int) int { // weekdays among days 0..n-1
	r := n % 7
	if r > 5 {
		r = 5
	}
	return n/7*5 + r
}

var wdNames = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
var wdShort = []string{"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	holidays := map[int]bool{}
	argc := map[string]int{"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2, "isoweek": 1, "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1}
	const ID = "ERROR invalid date"
	const BN = "ERROR bad number"
	const OR = "ERROR out of range"
	for sc.Scan() {
		f := strings.FieldsFunc(sc.Text(), func(r rune) bool { return r == ' ' || r == '\t' })
		if len(f) == 0 {
			continue
		}
		res := func() string {
			n, ok := argc[f[0]]
			if !ok || len(f)-1 != n {
				return "ERROR bad query"
			}
			a := f[1:]
			switch f[0] {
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
				return wdNames[d%7]
			case "add":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				k, ok := parseNum(a[1])
				if !ok {
					return BN
				}
				r := d + k
				if r < 0 || r > maxDay {
					return OR
				}
				return fmtDay(r)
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
				k, ok := parseNum(a[1])
				if !ok {
					return BN
				}
				y, m, dd := fromDay(d)
				t := y*12 + (m - 1) + k
				ny := floorDiv(t, 12)
				nm := t - ny*12 + 1
				if ny < 1 || ny > 9999 {
					return OR
				}
				if ml := monthLen(ny, nm); dd > ml {
					dd = ml
				}
				return fmt.Sprintf("%04d-%02d-%02d", ny, nm, dd)
			case "isoweek":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				wd := d % 7
				t := d - wd + 3
				ty, _, _ := fromDay(t)
				doy := t - daysBefore(ty) + 1
				return fmt.Sprintf("%04d-W%02d-%d", ty, 1+(doy-1)/7, wd+1)
			case "fromiso":
				s := a[0]
				if len(s) != 10 || s[4] != '-' || s[5] != 'W' || s[8] != '-' {
					return ID
				}
				for _, i := range []int{0, 1, 2, 3, 6, 7, 9} {
					if !isDig(s[i]) {
						return ID
					}
				}
				y, w, dd := atoi(s[0:4]), atoi(s[6:8]), atoi(s[9:10])
				if y < 1 || dd < 1 || dd > 7 || w < 1 || w > isoWeeks(y) {
					return ID
				}
				j := daysBefore(y) + 3
				mon := j - j%7
				r := mon + (w-1)*7 + dd - 1
				if r < 0 || r > maxDay {
					return OR
				}
				return fmtDay(r)
			case "nth":
				k := 0
				switch a[0] {
				case "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5":
					k, _ = parseNum(a[0])
				default:
					return BN
				}
				wd := -1
				for i, s := range wdShort {
					if s == a[1] {
						wd = i
					}
				}
				if wd < 0 {
					return "ERROR bad weekday"
				}
				y, m, ok := parseMonth(a[2])
				if !ok {
					return ID
				}
				first := toDay(y, m, 1)
				ml := monthLen(y, m)
				last := first + ml - 1
				var r int
				if k > 0 {
					f0 := first + ((wd-first%7)+7)%7
					r = f0 + (k-1)*7
				} else {
					l0 := last - ((last%7-wd)+7)%7
					r = l0 + (k+1)*7
				}
				if r < first || r > last {
					return "NONE"
				}
				return fmtDay(r)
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
				c := wdCount(d2+1) - wdCount(d1)
				for h := range holidays {
					if h >= d1 && h <= d2 {
						c--
					}
				}
				return fmt.Sprint(c)
			case "holiday":
				d, ok := parseDate(a[0])
				if !ok {
					return ID
				}
				if d%7 < 5 {
					holidays[d] = true
				}
				return "OK"
			}
			return "ERROR bad query"
		}()
		out.WriteString(res)
		out.WriteByte('\n')
	}
}
```