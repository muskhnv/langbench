This is a single-file Go program. It parses the CSV with a small state machine that handles quoted fields, `""` escapes, and embedded commas and newlines. A trailing `\n` does not start a new record. It then computes each column's stats: empty, int (count, min, max, sum), or text (count, maxlen in bytes). I haven't compiled or run it.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

func parseCSV(data []byte) [][]string {
	var recs [][]string
	i := 0
	n := len(data)
	for i < n {
		var rec []string
		for {
			var sb []byte
			if i < n && data[i] == '"' {
				i++
				for i < n {
					if data[i] == '"' {
						if i+1 < n && data[i+1] == '"' {
							sb = append(sb, '"')
							i += 2
						} else {
							i++
							break
						}
					} else {
						sb = append(sb, data[i])
						i++
					}
				}
				for i < n && data[i] != ',' && data[i] != '\n' {
					sb = append(sb, data[i])
					i++
				}
			} else {
				for i < n && data[i] != ',' && data[i] != '\n' {
					sb = append(sb, data[i])
					i++
				}
			}
			rec = append(rec, string(sb))
			if i < n && data[i] == ',' {
				i++
				continue
			}
			if i < n && data[i] == '\n' {
				i++
			}
			break
		}
		recs = append(recs, rec)
	}
	return recs
}

// parseInt returns value and ok if s matches ^-?[0-9]+$
func parseInt(s string) (int64, bool) {
	if len(s) == 0 {
		return 0, false
	}
	i := 0
	neg := false
	if s[0] == '-' {
		neg = true
		i = 1
	}
	if i >= len(s) {
		return 0, false
	}
	var v int64
	for ; i < len(s); i++ {
		c := s[i]
		if c < '0' || c > '9' {
			return 0, false
		}
		v = v*10 + int64(c-'0')
	}
	if neg {
		v = -v
	}
	return v, true
}

type colStat struct {
	nonEmpty int
	allInt   bool
	min, max int64
	sum      int64
	maxlen   int
}

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	data, _ := io.ReadAll(reader)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()

	recs := parseCSV(data)
	if len(recs) == 0 {
		return
	}
	header := recs[0]
	cols := len(header)
	stats := make([]colStat, cols)
	for j := range stats {
		stats[j].allInt = true
	}
	for _, rec := range recs[1:] {
		for j := 0; j < cols && j < len(rec); j++ {
			v := rec[j]
			st := &stats[j]
			if len(v) > st.maxlen {
				st.maxlen = len(v)
			}
			if len(v) == 0 {
				continue
			}
			st.nonEmpty++
			if st.allInt {
				iv, ok := parseInt(v)
				if !ok {
					st.allInt = false
				} else {
					if st.nonEmpty == 1 {
						st.min = iv
						st.max = iv
					} else {
						if iv < st.min {
							st.min = iv
						}
						if iv > st.max {
							st.max = iv
						}
					}
					st.sum += iv
				}
			}
		}
	}
	for j := 0; j < cols; j++ {
		st := &stats[j]
		h := header[j]
		if st.nonEmpty == 0 {
			w.WriteString(h + ": empty\n")
		} else if st.allInt {
			w.WriteString(h + ": int count=" + strconv.Itoa(st.nonEmpty) +
				" min=" + strconv.FormatInt(st.min, 10) +
				" max=" + strconv.FormatInt(st.max, 10) +
				" sum=" + strconv.FormatInt(st.sum, 10) + "\n")
		} else {
			w.WriteString(h + ": text count=" + strconv.Itoa(st.nonEmpty) +
				" maxlen=" + strconv.Itoa(st.maxlen) + "\n")
		}
	}
}
```