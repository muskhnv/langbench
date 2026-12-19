package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strconv"
)

type colStat struct {
	count  int
	allInt bool
	min    int64
	max    int64
	sum    int64
	maxlen int
}

func isInt(s string) bool {
	i := 0
	if len(s) > 0 && s[0] == '-' {
		i = 1
	}
	if i >= len(s) {
		return false
	}
	for ; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return false
		}
	}
	return true
}

func main() {
	data, _ := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<20))
	n := len(data)
	pos := 0

	parseField := func() string {
		if pos < n && data[pos] == '"' {
			pos++
			buf := make([]byte, 0, 16)
			for pos < n {
				c := data[pos]
				if c == '"' {
					if pos+1 < n && data[pos+1] == '"' {
						buf = append(buf, '"')
						pos += 2
						continue
					}
					pos++
					break
				}
				buf = append(buf, c)
				pos++
			}
			return string(buf)
		}
		start := pos
		for pos < n && data[pos] != ',' && data[pos] != '\n' {
			pos++
		}
		return string(data[start:pos])
	}

	parseRecord := func() []string {
		var fields []string
		for {
			fields = append(fields, parseField())
			if pos < n && data[pos] == ',' {
				pos++
				continue
			}
			if pos < n && data[pos] == '\n' {
				pos++
			}
			break
		}
		return fields
	}

	if n == 0 {
		return
	}
	header := parseRecord()
	stats := make([]colStat, len(header))
	for i := range stats {
		stats[i].allInt = true
	}
	for pos < n {
		rec := parseRecord()
		for i, v := range rec {
			if i >= len(stats) {
				break
			}
			st := &stats[i]
			if len(v) > st.maxlen {
				st.maxlen = len(v)
			}
			if len(v) == 0 {
				continue
			}
			st.count++
			if st.allInt {
				if isInt(v) {
					x, err := strconv.ParseInt(v, 10, 64)
					if err != nil {
						st.allInt = false
						continue
					}
					if st.count == 1 {
						st.min, st.max = x, x
					} else {
						if x < st.min {
							st.min = x
						}
						if x > st.max {
							st.max = x
						}
					}
					st.sum += x
				} else {
					st.allInt = false
				}
			}
		}
	}

	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for i, h := range header {
		st := stats[i]
		if st.count == 0 {
			fmt.Fprintf(w, "%s: empty\n", h)
		} else if st.allInt {
			fmt.Fprintf(w, "%s: int count=%d min=%d max=%d sum=%d\n", h, st.count, st.min, st.max, st.sum)
		} else {
			fmt.Fprintf(w, "%s: text count=%d maxlen=%d\n", h, st.count, st.maxlen)
		}
	}
}
