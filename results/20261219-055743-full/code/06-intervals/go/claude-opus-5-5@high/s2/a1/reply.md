The approach is to sort the intervals by their left endpoint and sweep through them once, merging as I go.

1. **Sort** all intervals by `l`.
2. **Merge** with a single pass. Keep a current interval `[curL, curR)`.
   - If the next interval starts at or before `curR`, it overlaps or touches, so extend `curR` to the larger of the two right ends. Using `≤` here is what makes `[1,3)` and `[3,5)` merge.
   - Otherwise, close off the current interval and start a new one.
3. **Total length**: sum `r - l` over the merged intervals. The union fits inside `[-10^18, 10^18]`, so the total is at most `2·10^18`. That is below the `int64` limit of about `9.2·10^18`, so there is no overflow.
4. **Edge case**: when `n = 0`, the program prints `0` for the count and then `0` for the total.

Input and output use buffered readers and writers, so 200 000 lines are handled quickly.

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
	a := make([]iv, n)
	for i := 0; i < n; i++ {
		l, _ := readInt()
		r, _ := readInt()
		a[i] = iv{l, r}
	}
	sort.Slice(a, func(i, j int) bool { return a[i].l < a[j].l })
	res := make([]iv, 0)
	for i := 0; i < n; i++ {
		if len(res) > 0 && a[i].l <= res[len(res)-1].r {
			if a[i].r > res[len(res)-1].r {
				res[len(res)-1].r = a[i].r
			}
		} else {
			res = append(res, a[i])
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