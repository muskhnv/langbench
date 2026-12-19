package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

type column struct {
	name     string
	count    int // non-empty values
	allInt   bool
	min, max int64
	sum      int64
	maxLen   int
}

// parseInt reports whether v matches ^-?[0-9]+$ and returns its value.
func parseInt(v []byte) (int64, bool) {
	neg := len(v) > 0 && v[0] == '-'
	if neg {
		v = v[1:]
	}
	if len(v) == 0 {
		return 0, false
	}
	var n int64
	for _, c := range v {
		if c < '0' || c > '9' {
			return 0, false
		}
		if n < 1e17 { // values are within ±10^12; guard only against absurd leading digits
			n = n*10 + int64(c-'0')
		}
	}
	if neg {
		n = -n
	}
	return n, true
}

func (c *column) add(v []byte) {
	if len(v) == 0 {
		return
	}
	c.count++
	c.maxLen = max(c.maxLen, len(v))
	if !c.allInt {
		return
	}
	n, ok := parseInt(v)
	if !ok {
		c.allInt = false
		return
	}
	if c.count == 1 {
		c.min, c.max = n, n
	} else {
		c.min, c.max = min(c.min, n), max(c.max, n)
	}
	c.sum += n
}

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}

	var cols []*column
	inHeader := true
	field := 0     // index of the current field within its record
	var buf []byte // unquoted value of a quoted field
	emit := func(v []byte) {
		if inHeader {
			cols = append(cols, &column{name: string(v), allInt: true})
		} else if field < len(cols) {
			cols[field].add(v)
		}
		field++
	}

	i, n := 0, len(data)
	for i < n {
		var value []byte
		if data[i] == '"' {
			i++
			buf = buf[:0]
			for i < n {
				if data[i] == '"' {
					if i+1 < n && data[i+1] == '"' {
						buf = append(buf, '"')
						i += 2
						continue
					}
					i++
					break
				}
				buf = append(buf, data[i])
				i++
			}
			value = buf
		} else {
			j := i
			for j < n && data[j] != ',' && data[j] != '\n' {
				j++
			}
			value = data[i:j]
			i = j
		}
		emit(value)
		if i >= n {
			break
		}
		if data[i] == ',' {
			i++
			if i == n { // trailing comma at EOF: one more empty field
				emit(nil)
			}
			continue
		}
		// newline: end of record
		inHeader = false
		field = 0
		i++
	}

	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for _, c := range cols {
		out.WriteString(c.name)
		switch {
		case c.count == 0:
			out.WriteString(": empty\n")
		case c.allInt:
			out.WriteString(": int count=" + strconv.Itoa(c.count) +
				" min=" + strconv.FormatInt(c.min, 10) +
				" max=" + strconv.FormatInt(c.max, 10) +
				" sum=" + strconv.FormatInt(c.sum, 10) + "\n")
		default:
			out.WriteString(": text count=" + strconv.Itoa(c.count) +
				" maxlen=" + strconv.Itoa(c.maxLen) + "\n")
		}
	}
}
