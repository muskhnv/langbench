```go
package main

import (
	"bufio"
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
	if len(s) == 0 {
		return false
	}
	i := 0
	if s[0] == '-' {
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

func parseRecords(data []byte) [][]string {
	var records [][]string
	n := len(data)
	pos := 0
	for pos < n {
		var fields []string
		for {
			var field string
			if pos < n && data[pos] == '"' {
				pos++
				var buf []byte
				for pos < n {
					if data[pos] == '"' {
						if pos+1 < n && data[pos+1] == '"' {
							buf = append(buf, '"')
							pos += 2
						} else {
							pos++
							break
						}
					} else {
						buf = append(buf, data[pos])
						pos++
					}
				}
				field = string(buf)
			} else {
				start := pos
				for pos < n && data[pos] != ',' && data[pos] != '\n' {
					pos++
				}
				field = string(data[start:pos])
			}
			fields = append(fields, field)
			if pos < n && data[pos] == ',' {
				pos++
				continue
			}
			if pos < n && data[pos] == '\n' {
				pos++
			}
			break
		}
		records = append(records, fields)
	}
	return records
}

func main() {
	data, _ := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<20))
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()

	records := parseRecords(data)
	if len(records) == 0 {
		return
	}
	header := records[0]
	ncol := len(header)
	stats := make([]colStat, ncol)
	for i := range stats {
		stats[i].allInt = true
	}
	for _, rec := range records[1:] {
		for c := 0; c < ncol && c < len(rec); c++ {
			v := rec[c]
			st := &stats[c]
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
						st.min = x
						st.max = x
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
	for c := 0; c < ncol; c++ {
		st := stats[c]
		h := header[c]
		if st.count == 0 {
			w.WriteString(h + ": empty\n")
		} else if st.allInt {
			w.WriteString(h + ": int count=" + strconv.Itoa(st.count) +
				" min=" + strconv.FormatInt(st.min, 10) +
				" max=" + strconv.FormatInt(st.max, 10) +
				" sum=" + strconv.FormatInt(st.sum, 10) + "\n")
		} else {
			w.WriteString(h + ": text count=" + strconv.Itoa(st.count) +
				" maxlen=" + strconv.Itoa(st.maxlen) + "\n")
		}
	}
}
```