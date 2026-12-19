```go
package main

import (
	"bufio"
	"io"
	"os"
	"strings"
)

var monthDays = [12]int{31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}
var weekdayNames = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
var maxDay int
var holidays = map[int]bool{}

func isLeap(y int) bool { return y%4 == 0 && (y%100 != 0 || y%400 == 0) }

func monthLen(y, m int) int {
	if m == 2 && isLeap(y) {
		return 29
	}
	return monthDays[m-1]
}

func daysBefore(y int) int {
	yy := y - 1
	return yy*365 + yy/4 - yy/100 + yy/400
}

// dayNum: 0 = 0001-01-01 (Monday)
func dayNum(y, m, d int) int {
	n := daysBefore(y)
	for i := 1; i < m; i++ {
		n += monthLen(y, i)
	}
	return n + d - 1
}

func fromDayNum(n int) (int, int, int) {
	y := n*400/146097 + 1
	for y > 1 && daysBefore(y) > n {
		y--
	}
	for daysBefore(y+1) <= n {
		y++
	}
	doy := n - daysBefore(y)
	m := 1
	for doy >= monthLen(y, m) {
		doy -= monthLen(y, m)
		m++
	}
	return y, m, doy + 1
}

// weekday index: 0 = Monday ... 6 = Sunday
func wd(n int) int { return n % 7 }

func isDigits(s string) bool {
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

func atoi(s string) int {
	n := 0
	for i := 0; i < len(s); i++ {
		n = n*10 + int(s[i]-'0')
	}
	return n
}

func parseDateParts(t string) (int, int, int, bool) {
	if len(t) != 10 || t[4] != '-' || t[7] != '-' {
		return 0, 0, 0, false
	}
	if !isDigits(t[0:4]) || !isDigits(t[5:7]) || !isDigits(t[8:10]) {
		return 0, 0, 0, false
	}
	y := atoi(t[0:4])
	m := atoi(t[5:7])
	d := atoi(t[8:10])
	if y < 1 || y > 9999 || m < 1 || m > 12 || d < 1 || d > monthLen(y, m) {
		return 0, 0, 0, false
	}
	return y, m, d, true
}

func parseDate(t string) (int, bool) {
	y, m, d, ok := parseDateParts(t)
	if !ok {
		return 0, false
	}
	return dayNum(y, m, d), true
}

func parseMonth(t string) (int, int, bool) {
	if len(t) != 7 || t[4] != '-' {
		return 0, 0, false
	}
	if !isDigits(t[0:4]) || !isDigits(t[5:7]) {
		return 0, 0, false
	}
	y := atoi(t[0:4])
	m := atoi(t[5:7])
	if y < 1 || y > 9999 || m < 1 || m > 12 {
		return 0, 0, false
	}
	return y, m, true
}

func numWeeks(y int) int {
	j1 := wd(dayNum(y, 1, 1))
	if j1 == 3 {
		return 53
	}
	if isLeap(y) && j1 == 2 {
		return 53
	}
	return 52
}

func parseWeek(t string) (int, int, int, bool) {
	if len(t) != 10 || t[4] != '-' || t[5] != 'W' || t[8] != '-' {
		return 0, 0, 0, false
	}
	if !isDigits(t[0:4]) || !isDigits(t[6:8]) || !isDigits(t[9:10]) {
		return 0, 0, 0, false
	}
	y := atoi(t[0:4])
	w := atoi(t[6:8])
	d := atoi(t[9:10])
	if y < 1 || y > 9999 || d < 1 || d > 7 {
		return 0, 0, 0, false
	}
	if w < 1 || w > numWeeks(y) {
		return 0, 0, 0, false
	}
	return y, w, d, true
}

func parseNum(t string) (int, bool) {
	neg := false
	rest := t
	if len(rest) > 0 && rest[0] == '-' {
		neg = true
		rest = rest[1:]
	}
	if len(rest) < 1 || len(rest) > 7 || !isDigits(rest) {
		return 0, false
	}
	v := atoi(rest)
	if neg {
		v = -v
	}
	return v, true
}

func parseCount(t string) (int, bool) {
	if len(t) == 1 && t[0] >= '1' && t[0] <= '5' {
		return int(t[0] - '0'), true
	}
	if len(t) == 2 && t[0] == '-' && t[1] >= '1' && t[1] <= '5' {
		return -int(t[1] - '0'), true
	}
	return 0, false
}

func weekdayIndex(t string) (int, bool) {
	switch t {
	case "Mon":
		return 0, true
	case "Tue":
		return 1, true
	case "Wed":
		return 2, true
	case "Thu":
		return 3, true
	case "Fri":
		return 4, true
	case "Sat":
		return 5, true
	case "Sun":
		return 6, true
	}
	return 0, false
}

func fmtDate(n int) string {
	y, m, d := fromDayNum(n)
	return pad(y, 4) + "-" + pad(m, 2) + "-" + pad(d, 2)
}

func pad(v, w int) string {
	s := ""
	for i := 0; i < w; i++ {
		s = string(rune('0'+v%10)) + s
		v /= 10
	}
	return s
}

// weekdays (Mon-Fri) among day indices 0..x-1
func wdCount(x int) int {
	r := x % 7
	if r > 5 {
		r = 5
	}
	return (x/7)*5 + r
}

func floorDiv12(a int) int {
	if a >= 0 {
		return a / 12
	}
	return -((-a + 11) / 12)
}

var argCount = map[string]int{
	"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2,
	"isoweek": 1, "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1,
}

func process(f []string) string {
	cmd := f[0]
	args := f[1:]
	want, known := argCount[cmd]
	if !known || len(args) != want {
		return "ERROR bad query"
	}
	const errDate = "ERROR invalid date"
	const errNum = "ERROR bad number"
	const errRange = "ERROR out of range"

	switch cmd {
	case "valid":
		if _, ok := parseDate(args[0]); ok {
			return "YES"
		}
		return "NO"

	case "weekday":
		n, ok := parseDate(args[0])
		if !ok {
			return errDate
		}
		return weekdayNames[wd(n)]

	case "add":
		n, ok := parseDate(args[0])
		if !ok {
			return errDate
		}
		k, ok := parseNum(args[1])
		if !ok {
			return errNum
		}
		r := n + k
		if r < 0 || r > maxDay {
			return errRange
		}
		return fmtDate(r)

	case "diff":
		a, ok := parseDate(args[0])
		if !ok {
			return errDate
		}
		b, ok := parseDate(args[1])
		if !ok {
			return errDate
		}
		return itoa(b - a)

	case "addmonths":
		y, m, d, ok := parseDateParts(args[0])
		if !ok {
			return errDate
		}
		k, ok := parseNum(args[1])
		if !ok {
			return errNum
		}
		total := y*12 + (m - 1) + k
		ny := floorDiv12(total)
		nm := total - ny*12
		if ny < 1 || ny > 9999 {
			return errRange
		}
		dd := d
		if ml := monthLen(ny, nm+1); dd > ml {
			dd = ml
		}
		return pad(ny, 4) + "-" + pad(nm+1, 2) + "-" + pad(dd, 2)

	case "isoweek":
		n, ok := parseDate(args[0])
		if !ok {
			return errDate
		}
		wdn := wd(n)
		t := n - wdn + 3
		ty, _, _ := fromDayNum(t)
		doy := t - daysBefore(ty) + 1
		week := 1 + (doy-1)/7
		return pad(ty, 4) + "-W" + pad(week, 2) + "-" + itoa(wdn+1)

	case "fromiso":
		y, w, d, ok := parseWeek(args[0])
		if !ok {
			return errDate
		}
		j4 := dayNum(y, 1, 4)
		mon1 := j4 - wd(j4)
		target := mon1 + 7*(w-1) + (d - 1)
		if target < 0 || target > maxDay {
			return errRange
		}
		return fmtDate(target)

	case "nth":
		k, ok := parseCount(args[0])
		if !ok {
			return errNum
		}
		wi, ok := weekdayIndex(args[1])
		if !ok {
			return "ERROR bad weekday"
		}
		y, m, ok := parseMonth(args[2])
		if !ok {
			return errDate
		}
		f := dayNum(y, m, 1)
		fw := wd(f)
		off := (wi - fw + 7) % 7
		ln := monthLen(y, m)
		cnt := (ln-1-off)/7 + 1
		if k > 0 {
			if k > cnt {
				return "NONE"
			}
			return fmtDate(f + off + 7*(k-1))
		}
		kk := -k
		if kk > cnt {
			return "NONE"
		}
		return fmtDate(f + off + 7*(cnt-kk))

	case "workdays":
		a, ok := parseDate(args[0])
		if !ok {
			return errDate
		}
		b, ok := parseDate(args[1])
		if !ok {
			return errDate
		}
		if a > b {
			a, b = b, a
		}
		cnt := wdCount(b+1) - wdCount(a)
		for h := range holidays {
			if h >= a && h <= b && wd(h) < 5 {
				cnt--
			}
		}
		return itoa(cnt)

	case "holiday":
		n, ok := parseDate(args[0])
		if !ok {
			return errDate
		}
		holidays[n] = true
		return "OK"
	}
	return "ERROR bad query"
}

func itoa(v int) string {
	if v == 0 {
		return "0"
	}
	neg := v < 0
	if neg {
		v = -v
	}
	s := ""
	for v > 0 {
		s = string(rune('0'+v%10)) + s
		v /= 10
	}
	if neg {
		s = "-" + s
	}
	return s
}

func main() {
	maxDay = dayNum(9999, 12, 31)
	data, _ := io.ReadAll(os.Stdin)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()

	lines := strings.Split(string(data), "\n")
	for _, line := range lines {
		f := strings.Fields(line)
		if len(f) == 0 {
			continue
		}
		w.WriteString(process(f))
		w.WriteString("\n")
	}
}
```