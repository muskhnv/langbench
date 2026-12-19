The program reads the whole input and parses it with a hand-written scanner. It updates each column's statistics as it reads each field.

**Parsing**
- A field that starts with `"` is quoted. It is read until a `"` that is not followed by another `"`, and each `""` inside becomes one `"`. Commas and newlines inside the quotes are kept as part of the value.
- A field that does not start with `"` runs until the next `,`, `\n`, or end of input.
- A record ends at `\n` or end of input. If the input ends right after a `\n`, parsing stops, so a trailing newline does not create an empty record.

**Statistics per column**
- `count` is the number of non-empty values.
- `maxlen` is the longest value in bytes, measured after unquoting. In the example, `"likes ""quotes"""` has length 14.
- `allInt` stays true only while every non-empty value passes a manual `^-?[0-9]+$` check. The manual check matters because `strconv.ParseInt` alone would also accept `+5`.
- Values that pass the check are parsed as 64-bit integers to update `min`, `max` and `sum`. Leading zeros and `-0` therefore print as `7` and `0`.

**Output**
- A column with `count == 0` prints `empty`. This also covers the case with no data records.
- If not empty, a column where every non-empty value is an integer prints as `int`.
- Any other column prints as `text`.

```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strconv"
)

type stat struct {
	count  int
	maxlen int
	allInt bool
	min    int64
	max    int64
	sum    int64
}

func isInt(s string) bool {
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
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	n := len(data)
	i := 0
	var headers []string
	var stats []stat
	first := true
	buf := make([]byte, 0, 64)
	for i < n || first {
		col := 0
		var rec []string
		for {
			var val string
			if i < n && data[i] == '"' {
				i++
				buf = buf[:0]
				for i < n {
					if data[i] == '"' {
						if i+1 < n && data[i+1] == '"' {
							buf = append(buf, '"')
							i += 2
						} else {
							i++
							break
						}
					} else {
						buf = append(buf, data[i])
						i++
					}
				}
				val = string(buf)
			} else {
				st := i
				for i < n && data[i] != ',' && data[i] != '\n' {
					i++
				}
				val = string(data[st:i])
			}
			if first {
				rec = append(rec, val)
			} else if col < len(stats) {
				s := &stats[col]
				if len(val) > s.maxlen {
					s.maxlen = len(val)
				}
				if len(val) > 0 {
					s.count++
					if s.allInt {
						if isInt(val) {
							v, err := strconv.ParseInt(val, 10, 64)
							if err != nil {
								s.allInt = false
							} else {
								if s.count == 1 || v < s.min {
									s.min = v
								}
								if s.count == 1 || v > s.max {
									s.max = v
								}
								s.sum += v
							}
						} else {
							s.allInt = false
						}
					}
				}
			}
			col++
			if i < n && data[i] == ',' {
				i++
				continue
			}
			if i < n && data[i] == '\n' {
				i++
			}
			break
		}
		if first {
			headers = rec
			stats = make([]stat, len(headers))
			for k := range stats {
				stats[k].allInt = true
			}
			first = false
		}
	}
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for k, h := range headers {
		s := stats[k]
		if s.count == 0 {
			fmt.Fprintf(w, "%s: empty\n", h)
		} else if s.allInt {
			fmt.Fprintf(w, "%s: int count=%d min=%d max=%d sum=%d\n", h, s.count, s.min, s.max, s.sum)
		} else {
			fmt.Fprintf(w, "%s: text count=%d maxlen=%d\n", h, s.count, s.maxlen)
		}
	}
}
```