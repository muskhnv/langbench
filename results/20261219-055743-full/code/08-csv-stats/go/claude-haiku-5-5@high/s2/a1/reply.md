```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

// parseCSV parses the whole input into records of fields.
func parseCSV(data []byte) [][]string {
	n := len(data)
	i := 0
	var records [][]string
	for i < n {
		var fields []string
		for {
			var val string
			if i < n && data[i] == '"' {
				i++
				var sb strings.Builder
				for i < n {
					if data[i] == '"' {
						if i+1 < n && data[i+1] == '"' {
							sb.WriteByte('"')
							i += 2
						} else {
							i++
							break
						}
					} else {
						sb.WriteByte(data[i])
						i++
					}
				}
				val = sb.String()
			} else {
				start := i
				for i < n && data[i] != ',' && data[i] != '\n' {
					i++
				}
				val = string(data[start:i])
			}
			fields = append(fields, val)
			if i >= n {
				break
			}
			if data[i] == ',' {
				i++
				continue
			}
			// data[i] == '\n'
			i++
			break
		}
		records = append(records, fields)
	}
	return records
}

func isInteger(s string) bool {
	if len(s) == 0 {
		return false
	}
	j := 0
	if s[0] == '-' {
		j = 1
	}
	if j >= len(s) {
		return false
	}
	for ; j < len(s); j++ {
		if s[j] < '0' || s[j] > '9' {
			return false
		}
	}
	return true
}

func main() {
	data, _ := io.ReadAll(os.Stdin)
	records := parseCSV(data)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()

	if len(records) == 0 {
		return
	}
	header := records[0]
	rows := records[1:]

	for j, h := range header {
		count := 0
		allInt := true
		var mn, mx, sum int64
		maxlen := 0
		first := true
		for _, row := range rows {
			if j >= len(row) {
				continue
			}
			v := row[j]
			if len(v) == 0 {
				continue
			}
			count++
			if len(v) > maxlen {
				maxlen = len(v)
			}
			if allInt {
				if isInteger(v) {
					x, err := strconv.ParseInt(v, 10, 64)
					if err != nil {
						allInt = false
						continue
					}
					if first {
						mn, mx = x, x
						first = false
					} else {
						if x < mn {
							mn = x
						}
						if x > mx {
							mx = x
						}
					}
					sum += x
				} else {
					allInt = false
				}
			}
		}
		if count == 0 {
			fmt.Fprintf(w, "%s: empty\n", h)
		} else if allInt {
			fmt.Fprintf(w, "%s: int count=%d min=%d max=%d sum=%d\n", h, count, mn, mx, sum)
		} else {
			fmt.Fprintf(w, "%s: text count=%d maxlen=%d\n", h, count, maxlen)
		}
	}
}
```