Dates are mapped to a day number counted from 0001-01-01 (day 0, a Monday). All arithmetic and weekday work is done on that number, so no query ever steps through the calendar day by day.

**Day number.** Days before year `y` are `(y-1)*365 + (y-1)/4 - (y-1)/100 + (y-1)/400`. Add the month lengths before `m`, then `d-1`.

**Reverse conversion.** Start from the estimate `n/366 + 1`, which is never too large. Step the year forward while the next year starts on or before `n`. That takes at most a few dozen steps, then the month and day are peeled off.

**Weekday.** `n % 7` gives the weekday, with 0 meaning Monday.

**ISO week.**
- `isoweek`: the week's Thursday is `T = n - wd + 3`. Its calendar year is the ISO year, and `1 + (doy(T)-1)/7` is the week number.
- `fromiso`: the Monday of week 1 is January 4 minus its weekday. Add `(w-1)*7 + (d-1)` to that Monday, then range-check the result.
- A year has 53 weeks if January 1 is a Thursday, or if it is a leap year and January 1 is a Wednesday.

**addmonths.** Compute the month index `Y*12 + (M-1) + N` with floor division. Check that the target year is in 0001–9999, then clamp the day to that month's length.

**nth.**
- The first matching weekday of the month falls on day `1 + (target - wd1 + 7) % 7`.
- For positive `K`, step forward `(K-1)` weeks and check the result does not pass the month length.
- For negative `K`, find the last occurrence, step back `(|K|-1)` weeks, and check the result is at least day 1.

**workdays.** The number of Mon–Fri days in `[0, n)` is `n/7*5 + min(n%7, 5)`. Take the difference of that function at the two ends, then subtract the stored weekday holidays that fall in the range. There are at most 3000 holidays, so scanning them is cheap.

**Errors.** The command and its argument count are checked first. Then each argument is checked left to right with its own validator, so the first bad argument determines the message. Out-of-range results are checked last.

```go
package main

import (
	"bufio"
	"os"
	"strconv"
	"strings"
)

var cum = [13]int{0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365}

func isLeap(y int) bool { return y%4 == 0 && (y%100 != 0 || y%400 == 0) }
func mlen(y, m int) int {
	if m == 2 && isLeap(y) {
		return 29
	}
	return []int{0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}[m]
}
func daysBefore(y int) int {
	p := y - 1
	return p*365 + p/4 - p/100 + p/400
}
func toN(y, m, d int) int {
	n := daysBefore(y) + cum[m-1] + d - 1
	if m > 2 && isLeap(y) {
		n++
	}
	return n
}
func fromN(n int) (int, int, int) {
	y := n/366 + 1
	for daysBefore(y+1) <= n {
		y++
	}
	r := n - daysBefore(y)
	m := 1
	for r >= mlen(y, m) {
		r -= mlen(y, m)
		m++
	}
	return y, m, r + 1
}

const maxN = 3652058 // 9999-12-31

func fmtDate(n int) string {
	y, m, d := fromN(n)
	return pad(y, 4) + "-" + pad(m, 2) + "-" + pad(d, 2)
}
func pad(v, w int) string {
	s := strconv.Itoa(v)
	for len(s) < w {
		s = "0" + s
	}
	return s
}
func digits(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}
func atoi(s string) int { v, _ := strconv.Atoi(s); return v }

func parseDate(s string) (int, bool) {
	if len(s) != 10 || s[4] != '-' || s[7] != '-' || !digits(s[0:4]) || !digits(s[5:7]) || !digits(s[8:10]) {
		return 0, false
	}
	y, m, d := atoi(s[0:4]), atoi(s[5:7]), atoi(s[8:10])
	if y < 1 || m < 1 || m > 12 || d < 1 || d > mlen(y, m) {
		return 0, false
	}
	return toN(y, m, d), true
}
func parseMonth(s string) (int, int, bool) {
	if len(s) != 7 || s[4] != '-' || !digits(s[0:4]) || !digits(s[5:7]) {
		return 0, 0, false
	}
	y, m := atoi(s[0:4]), atoi(s[5:7])
	if y < 1 || m < 1 || m > 12 {
		return 0, 0, false
	}
	return y, m, true
}
func weeksIn(y int) int {
	w := toN(y, 1, 1) % 7
	if w == 3 || (w == 2 && isLeap(y)) {
		return 53
	}
	return 52
}
func parseISO(s string) (int, int, int, bool) {
	if len(s) != 10 || s[4] != '-' || s[5] != 'W' || s[8] != '-' || !digits(s[0:4]) || !digits(s[6:8]) || !digits(s[9:10]) {
		return 0, 0, 0, false
	}
	y, w, d := atoi(s[0:4]), atoi(s[6:8]), atoi(s[9:10])
	if y < 1 || d < 1 || d > 7 || w < 1 || w > weeksIn(y) {
		return 0, 0, 0, false
	}
	return y, w, d, true
}
func parseNum(s string) (int, bool) {
	t := s
	neg := false
	if len(t) > 0 && t[0] == '-' {
		neg = true
		t = t[1:]
	}
	if len(t) < 1 || len(t) > 7 || !digits(t) {
		return 0, false
	}
	v := atoi(t)
	if neg {
		v = -v
	}
	return v, true
}
func parseK(s string) (int, bool) {
	switch s {
	case "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5":
		return atoi(s), true
	}
	return 0, false
}

var wdNames = []string{"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
var wdFull = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}

func parseWD(s string) (int, bool) {
	for i, n := range wdNames {
		if n == s {
			return i, true
		}
	}
	return 0, false
}
func wkCount(n int) int { // weekdays in [0,n)
	r := n % 7
	if r > 5 {
		r = 5
	}
	return n/7*5 + r
}

var argc = map[string]int{"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2, "isoweek": 1, "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1}

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	holSet := map[int]bool{}
	var hols []int
	const ID = "ERROR invalid date"
	const BN = "ERROR bad number"
	const OR = "ERROR out of range"
	for sc.Scan() {
		f := strings.Fields(sc.Text())
		if len(f) == 0 {
			continue
		}
		res := ""
		c, ok := argc[f[0]]
		if !ok || len(f)-1 != c {
			res = "ERROR bad query"
		} else {
			a := f[1:]
			switch f[0] {
			case "valid":
				if _, ok := parseDate(a[0]); ok {
					res = "YES"
				} else {
					res = "NO"
				}
			case "weekday":
				n, ok := parseDate(a[0])
				if !ok {
					res = ID
				} else {
					res = wdFull[n%7]
				}
			case "add":
				n, ok := parseDate(a[0])
				if !ok {
					res = ID
					break
				}
				k, ok := parseNum(a[1])
				if !ok {
					res = BN
					break
				}
				r := n + k
				if r < 0 || r > maxN {
					res = OR
				} else {
					res = fmtDate(r)
				}
			case "diff":
				n1, ok := parseDate(a[0])
				if !ok {
					res = ID
					break
				}
				n2, ok := parseDate(a[1])
				if !ok {
					res = ID
					break
				}
				res = strconv.Itoa(n2 - n1)
			case "addmonths":
				n, ok := parseDate(a[0])
				if !ok {
					res = ID
					break
				}
				k, ok := parseNum(a[1])
				if !ok {
					res = BN
					break
				}
				y, m, d := fromN(n)
				idx := y*12 + (m - 1) + k
				ty := idx / 12
				tm := idx % 12
				if tm < 0 {
					tm += 12
					ty--
				}
				tm++
				if ty < 1 || ty > 9999 {
					res = OR
					break
				}
				if d > mlen(ty, tm) {
					d = mlen(ty, tm)
				}
				res = fmtDate(toN(ty, tm, d))
			case "isoweek":
				n, ok := parseDate(a[0])
				if !ok {
					res = ID
					break
				}
				t := n - n%7 + 3
				ty, tm, td := fromN(t)
				doy := t - toN(ty, 1, 1) + 1
				_ = tm
				_ = td
				w := 1 + (doy-1)/7
				res = pad(ty, 4) + "-W" + pad(w, 2) + "-" + strconv.Itoa(n%7+1)
			case "fromiso":
				y, w, d, ok := parseISO(a[0])
				if !ok {
					res = ID
					break
				}
				j4 := toN(y, 1, 4)
				mon := j4 - j4%7
				r := mon + (w-1)*7 + (d - 1)
				if r < 0 || r > maxN {
					res = OR
				} else {
					res = fmtDate(r)
				}
			case "nth":
				k, ok := parseK(a[0])
				if !ok {
					res = BN
					break
				}
				wd, ok := parseWD(a[1])
				if !ok {
					res = "ERROR bad weekday"
					break
				}
				y, m, ok := parseMonth(a[2])
				if !ok {
					res = ID
					break
				}
				first := toN(y, m, 1)
				w1 := first % 7
				fd := 1 + (wd-w1+7)%7
				L := mlen(y, m)
				var day int
				if k > 0 {
					day = fd + (k-1)*7
					if day > L {
						res = "NONE"
						break
					}
				} else {
					last := fd + 7*((L-fd)/7)
					day = last - (-k-1)*7
					if day < 1 {
						res = "NONE"
						break
					}
				}
				res = fmtDate(toN(y, m, day))
			case "workdays":
				n1, ok := parseDate(a[0])
				if !ok {
					res = ID
					break
				}
				n2, ok := parseDate(a[1])
				if !ok {
					res = ID
					break
				}
				if n1 > n2 {
					n1, n2 = n2, n1
				}
				cnt := wkCount(n2+1) - wkCount(n1)
				for _, h := range hols {
					if h >= n1 && h <= n2 {
						cnt--
					}
				}
				res = strconv.Itoa(cnt)
			case "holiday":
				n, ok := parseDate(a[0])
				if !ok {
					res = ID
					break
				}
				if !holSet[n] {
					holSet[n] = true
					if n%7 < 5 {
						hols = append(hols, n)
					}
				}
				res = "OK"
			}
		}
		out.WriteString(res)
		out.WriteByte('\n')
	}
}
```