The approach: read all intervals, sort them by left endpoint, then sweep once, extending the current merged interval whenever the next one starts at or before its right end (so touching intervals like `[1,3)` and `[3,5)` merge). The union length is at most 2·10¹⁸, which fits in `int64`. For `n = 0` the program prints `0` and then `0`.

```go
package main

import (
	"bufio"
	"os"
	"sort"
	"strconv"
)

type iv struct {
	l, r int64
}

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	writer := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer writer.Flush()

	scanner := bufio.NewScanner(reader)
	scanner.Buffer(make([]byte, 1<<20), 1<<20)
	scanner.Split(bufio.ScanWords)

	nextInt := func() (int64, bool) {
		if !scanner.Scan() {
			return 0, false
		}
		v, err := strconv.ParseInt(scanner.Text(), 10, 64)
		if err != nil {
			return 0, false
		}
		return v, true
	}

	nv, ok := nextInt()
	if !ok {
		writer.WriteString("0\n0\n")
		return
	}
	n := int(nv)
	ivs := make([]iv, 0, n)
	for i := 0; i < n; i++ {
		l, ok1 := nextInt()
		r, ok2 := nextInt()
		if !ok1 || !ok2 {
			break
		}
		ivs = append(ivs, iv{l, r})
	}

	sort.Slice(ivs, func(i, j int) bool {
		if ivs[i].l != ivs[j].l {
			return ivs[i].l < ivs[j].l
		}
		return ivs[i].r < ivs[j].r
	})

	var merged []iv
	for _, x := range ivs {
		if len(merged) > 0 && x.l <= merged[len(merged)-1].r {
			if x.r > merged[len(merged)-1].r {
				merged[len(merged)-1].r = x.r
			}
		} else {
			merged = append(merged, x)
		}
	}

	var total int64
	for _, m := range merged {
		total += m.r - m.l
	}

	writer.WriteString(strconv.Itoa(len(merged)))
	writer.WriteString("\n")
	for _, m := range merged {
		writer.WriteString(strconv.FormatInt(m.l, 10))
		writer.WriteString(" ")
		writer.WriteString(strconv.FormatInt(m.r, 10))
		writer.WriteString("\n")
	}
	writer.WriteString(strconv.FormatInt(total, 10))
	writer.WriteString("\n")
}
```