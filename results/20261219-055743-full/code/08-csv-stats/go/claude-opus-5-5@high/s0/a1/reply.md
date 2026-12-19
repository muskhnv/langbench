The program reads the whole input, parses it with a small state machine, and keeps running statistics for each column.

**Parsing records**
- At the start of a field, an opening `"` means a quoted field. It runs until a `"` that is not followed by another `"`.
- Inside a quoted field, `""` becomes one `"`. Commas and newlines are kept as part of the value.
- An unquoted field runs until the next `,`, `\n` or end of input.
- After a field, a `,` means another field follows, even if the input ends right there. That case gives a trailing empty field.
- A `\n` or end of input ends the record.
- The outer loop only starts a new record while bytes remain, so a final `\n` does not create an extra record.

**Statistics per column**
- `count` is the number of non-empty values.
- `maxlen` is the longest unquoted value length in bytes.
- An all-integer flag starts true and is cleared by any non-empty value that fails the integer check.
- `min`, `max` and `sum` are updated for each integer value.

**Integer check**
- A value is accepted only if it is an optional leading `-` followed by one or more digits. This rejects `+5` and `1.0`.
- `strconv.ParseInt` then converts it, so `007` prints as `7` and `-0` as `0`.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

type col struct {
	count  int
	allInt bool
	min    int64
	max    int64
	sum    int64
	maxlen int
}

func isInt(b []byte) bool {
	i := 0
	if len(b) > 0 && b[0] == '-' {
		i = 1
	}
	if i >= len(b) {
		return false
	}
	for ; i < len(b); i++ {
		if b[i] < '0' || b[i] > '9' {
			return false
		}
	}
	return true
}

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	n := len(data)
	pos := 0
	buf := make([]byte, 0, 1024)

	parseField := func() []byte {
		buf = buf[:0]
		if pos < n && data[pos] == '"' {
			pos++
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
			// skip anything until delimiter (shouldn't happen)
			for pos < n && data[pos] != ',' && data[pos] != '\n' {
				buf = append(buf, data[pos])
				pos++
			}
		} else {
			for pos < n && data[pos] != ',' && data[pos] != '\n' {
				buf = append(buf, data[pos])
				pos++
			}
		}
		return buf
	}

	var headers []string
	var cols []*col
	first := true
	for pos < n {
		idx := 0
		for {
			v := parseField()
			if first {
				headers = append(headers, string(v))
				cols = append(cols, &col{allInt: true})
			} else if idx < len(cols) {
				c := cols[idx]
				if len(v) > c.maxlen {
					c.maxlen = len(v)
				}
				if len(v) > 0 {
					c.count++
					if c.allInt {
						if isInt(v) {
							x, _ := strconv.ParseInt(string(v), 10, 64)
							if c.count == 1 {
								c.min, c.max = x, x
							} else {
								if x < c.min {
									c.min = x
								}
								if x > c.max {
									c.max = x
								}
							}
							c.sum += x
						} else {
							c.allInt = false
						}
					}
				}
			}
			idx++
			if pos < n && data[pos] == ',' {
				pos++
				continue
			}
			if pos < n && data[pos] == '\n' {
				pos++
			}
			break
		}
		first = false
	}

	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for i, h := range headers {
		c := cols[i]
		w.WriteString(h)
		if c.count == 0 {
			w.WriteString(": empty\n")
		} else if c.allInt {
			w.WriteString(": int count=" + strconv.Itoa(c.count) +
				" min=" + strconv.FormatInt(c.min, 10) +
				" max=" + strconv.FormatInt(c.max, 10) +
				" sum=" + strconv.FormatInt(c.sum, 10) + "\n")
		} else {
			w.WriteString(": text count=" + strconv.Itoa(c.count) +
				" maxlen=" + strconv.Itoa(c.maxlen) + "\n")
		}
	}
}
```