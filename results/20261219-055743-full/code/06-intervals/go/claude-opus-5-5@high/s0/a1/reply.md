Sort the intervals by left endpoint, then sweep through them once:

- Keep a current merged interval `[cl, cr)`.
- If the next interval starts at or before `cr` (`l <= cr`), it overlaps or touches, so extend `cr` to `max(cr, r)`.
- Otherwise, emit the current interval and start a new one.

The total length is at most 2·10^18, which fits in `int64` (the limit is about 9.22·10^18). Input and output use buffered I/O. When `n = 0`, the program prints `0` for the count and `0` for the total length.

```go
package main

import (
	"bufio"
	"os"
	"sort"
	"strconv"
)

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	writer := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer writer.Flush()

	readInt := func() (int64, bool) {
		var n int64
		c, err := reader.ReadByte()
		for err == nil && (c == ' ' || c == '\n' || c == '\r' || c == '\t') {
			c, err = reader.ReadByte()
		}
		if err != nil {
			return 0, false
		}
		neg := false
		if c == '-' {
			neg = true
			c, _ = reader.ReadByte()
		} else if c == '+' {
			c, _ = reader.ReadByte()
		}
		for c >= '0' && c <= '9' {
			n = n*10 + int64(c-'0')
			c, err = reader.ReadByte()
			if err != nil {
				break
			}
		}
		if neg {
			n = -n
		}
		return n, true
	}

	nn, ok := readInt()
	if !ok {
		nn = 0
	}
	n := int(nn)
	type iv struct{ l, r int64 }
	a := make([]iv, 0, n)
	for i := 0; i < n; i++ {
		l, ok1 := readInt()
		r, ok2 := readInt()
		if !ok1 || !ok2 {
			break
		}
		a = append(a, iv{l, r})
	}
	sort.Slice(a, func(i, j int) bool { return a[i].l < a[j].l })
	res := make([]iv, 0)
	for _, x := range a {
		if len(res) > 0 && x.l <= res[len(res)-1].r {
			if x.r > res[len(res)-1].r {
				res[len(res)-1].r = x.r
			}
		} else {
			res = append(res, x)
		}
	}
	var total int64
	writer.WriteString(strconv.Itoa(len(res)))
	writer.WriteByte('\n')
	for _, x := range res {
		total += x.r - x.l
		writer.WriteString(strconv.FormatInt(x.l, 10))
		writer.WriteByte(' ')
		writer.WriteString(strconv.FormatInt(x.r, 10))
		writer.WriteByte('\n')
	}
	writer.WriteString(strconv.FormatInt(total, 10))
	writer.WriteByte('\n')
}
```