package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"slices"
	"strconv"
	"strings"
)

// Dates are day numbers: 0001-01-01 is day 0 (a Monday), so n%7 is the
// weekday with 0 = Monday.

const maxDay = 3652058 // 9999-12-31

// queryError is the text after "ERROR " in a failed query's output.
type queryError string

func (e queryError) Error() string { return string(e) }

const (
	errQuery   = queryError("bad query")
	errDate    = queryError("invalid date")
	errNumber  = queryError("bad number")
	errWeekday = queryError("bad weekday")
	errRange   = queryError("out of range")
)

var (
	wdShort = []string{"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
	counts  = []string{"1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5"}
	wdLong  = []string{"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
	arity   = map[string]int{"valid": 1, "weekday": 1, "add": 2, "diff": 2, "addmonths": 2,
		"isoweek": 1, "fromiso": 1, "nth": 3, "workdays": 2, "holiday": 1}
)

func isLeap(y int) bool { return y%4 == 0 && (y%100 != 0 || y%400 == 0) }

func monthLen(y, m int) int {
	lengths := [12]int{31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31}
	if m == 2 && isLeap(y) {
		return 29
	}
	return lengths[m-1]
}

// yearStart is the day number of January 1 of year y.
func yearStart(y int) int {
	p := y - 1
	return p*365 + p/4 - p/100 + p/400
}

func toDays(y, m, d int) int {
	n := yearStart(y)
	for i := 1; i < m; i++ {
		n += monthLen(y, i)
	}
	return n + d - 1
}

func fromDays(n int) (y, m, d int) {
	y = n*400/146097 + 1 // within one of the true year
	for yearStart(y) > n {
		y--
	}
	for yearStart(y+1) <= n {
		y++
	}
	r := n - yearStart(y)
	m = 1
	for r >= monthLen(y, m) {
		r -= monthLen(y, m)
		m++
	}
	return y, m, r + 1
}

func formatDate(n int) (string, error) {
	if n < 0 || n > maxDay {
		return "", errRange
	}
	y, m, d := fromDays(n)
	return fmt.Sprintf("%04d-%02d-%02d", y, m, d), nil
}

func isDigit(c byte) bool { return c >= '0' && c <= '9' }

// matches checks tok against a pattern where '9' stands for any digit and
// every other character must match literally.
func matches(tok, pattern string) bool {
	if len(tok) != len(pattern) {
		return false
	}
	for i := range len(pattern) {
		if pattern[i] == '9' && !isDigit(tok[i]) || pattern[i] != '9' && tok[i] != pattern[i] {
			return false
		}
	}
	return true
}

// atoi converts a string already known to consist of digits.
func atoi(s string) int {
	v := 0
	for i := range len(s) {
		v = v*10 + int(s[i]-'0')
	}
	return v
}

func parseDate(tok string) (int, bool) {
	if !matches(tok, "9999-99-99") {
		return 0, false
	}
	y, m, d := atoi(tok[0:4]), atoi(tok[5:7]), atoi(tok[8:10])
	if y < 1 || m < 1 || m > 12 || d < 1 || d > monthLen(y, m) {
		return 0, false
	}
	return toDays(y, m, d), true
}

func dateArg(tok string) (int, error) {
	if n, ok := parseDate(tok); ok {
		return n, nil
	}
	return 0, errDate
}

func numberArg(tok string) (int, error) {
	digits, negative := strings.CutPrefix(tok, "-")
	if len(digits) < 1 || len(digits) > 7 || !matches(digits, strings.Repeat("9", len(digits))) {
		return 0, errNumber
	}
	if negative {
		return -atoi(digits), nil
	}
	return atoi(digits), nil
}

func isoWeeks(y int) int {
	jan1 := yearStart(y) % 7
	if jan1 == 3 || jan1 == 2 && isLeap(y) {
		return 53
	}
	return 52
}

func addMonths(n, k int) (string, error) {
	y, m, d := fromDays(n)
	idx := y*12 + (m - 1) + k // months since 0000-01
	if idx < 12 || idx >= 10000*12 {
		return "", errRange
	}
	ny, nm := idx/12, idx%12+1
	return formatDate(toDays(ny, nm, min(d, monthLen(ny, nm))))
}

func isoWeek(n int) string {
	wd := n % 7
	thu := n - wd + 3
	ty, _, _ := fromDays(thu)
	week := (thu-yearStart(ty))/7 + 1
	return fmt.Sprintf("%04d-W%02d-%d", ty, week, wd+1)
}

func fromISO(tok string) (string, error) {
	if !matches(tok, "9999-W99-9") {
		return "", errDate
	}
	y, w, d := atoi(tok[0:4]), atoi(tok[6:8]), atoi(tok[9:10])
	if y < 1 || d < 1 || d > 7 || w < 1 || w > isoWeeks(y) {
		return "", errDate
	}
	jan4 := yearStart(y) + 3
	week1 := jan4 - jan4%7 // Monday of the week containing January 4
	return formatDate(week1 + (w-1)*7 + d - 1)
}

func nth(ktok, wtok, mtok string) (string, error) {
	if !slices.Contains(counts, ktok) {
		return "", errNumber
	}
	k, _ := strconv.Atoi(ktok)
	wd := slices.Index(wdShort, wtok)
	if wd < 0 {
		return "", errWeekday
	}
	if !matches(mtok, "9999-99") {
		return "", errDate
	}
	y, m := atoi(mtok[0:4]), atoi(mtok[5:7])
	if y < 1 || m < 1 || m > 12 {
		return "", errDate
	}
	first := toDays(y, m, 1)
	last := first + monthLen(y, m) - 1
	var n int
	if k > 0 {
		n = first + (wd-first%7+7)%7 + (k-1)*7
	} else {
		n = last - (last%7-wd+7)%7 + (k+1)*7
	}
	if n < first || n > last {
		return "NONE", nil
	}
	return formatDate(n)
}

// weekdaysBefore counts the Monday-to-Friday days among day numbers 0 .. n-1.
func weekdaysBefore(n int) int { return n/7*5 + min(n%7, 5) }

type calendar struct {
	holidays []int // sorted, distinct, Monday-to-Friday only
}

func (c *calendar) workdays(a, b int) int {
	lo, hi := min(a, b), max(a, b)
	i, _ := slices.BinarySearch(c.holidays, lo)
	j, _ := slices.BinarySearch(c.holidays, hi+1)
	return weekdaysBefore(hi+1) - weekdaysBefore(lo) - (j - i)
}

func (c *calendar) addHoliday(n int) {
	if n%7 >= 5 {
		return
	}
	if i, found := slices.BinarySearch(c.holidays, n); !found {
		c.holidays = slices.Insert(c.holidays, i, n)
	}
}

func (c *calendar) run(cmd string, args []string) (string, error) {
	if want, ok := arity[cmd]; !ok || want != len(args) {
		return "", errQuery
	}
	switch cmd {
	case "valid":
		if _, ok := parseDate(args[0]); ok {
			return "YES", nil
		}
		return "NO", nil
	case "fromiso":
		return fromISO(args[0])
	case "nth":
		return nth(args[0], args[1], args[2])
	}

	// Every remaining command starts with a date.
	a, err := dateArg(args[0])
	if err != nil {
		return "", err
	}
	switch cmd {
	case "weekday":
		return wdLong[a%7], nil
	case "isoweek":
		return isoWeek(a), nil
	case "holiday":
		c.addHoliday(a)
		return "OK", nil
	case "add", "addmonths":
		k, err := numberArg(args[1])
		if err != nil {
			return "", err
		}
		if cmd == "add" {
			return formatDate(a + k)
		}
		return addMonths(a, k)
	}
	b, err := dateArg(args[1])
	if err != nil {
		return "", err
	}
	if cmd == "diff" {
		return strconv.Itoa(b - a), nil
	}
	return strconv.Itoa(c.workdays(a, b)), nil
}

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()

	var cal calendar
	for line := range strings.SplitSeq(string(data), "\n") {
		toks := strings.FieldsFunc(line, func(r rune) bool { return r == ' ' || r == '\t' })
		if len(toks) == 0 {
			continue
		}
		if res, err := cal.run(toks[0], toks[1:]); err != nil {
			out.WriteString("ERROR " + err.Error())
		} else {
			out.WriteString(res)
		}
		out.WriteByte('\n')
	}
}
