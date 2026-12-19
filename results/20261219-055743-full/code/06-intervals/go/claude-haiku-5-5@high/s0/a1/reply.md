The approach: read all intervals, sort them by left endpoint, then sweep once. An interval merges into the current one when its left endpoint is at most the current right endpoint, which covers both overlapping and touching intervals. The union length fits in `int64` because all endpoints lie in [-10^18, 10^18], so the total is at most 2·10^18. For `n = 0` the program prints `0` and then `0`.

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
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 1<<20), 1<<20)
	scanner.Split(bufio.ScanWords)

	readInt := func() int64 {
		scanner.Scan()
		v, _ := strconv.ParseInt(scanner.Text(), 10, 64)
		return v
	}

	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()

	if !scanner.Scan() {
		w.WriteString("0\n0\n")
		return
	}
	n64, _ := strconv.ParseInt(scanner.Text(), 10, 64)
	n := int(n64)

	ivs := make([]iv, n)
	for i := 0; i < n; i++ {
		l := readInt()
		r := readInt()
		ivs[i] = iv{l, r}
	}

	sort.Slice(ivs, func(a, b int) bool {
		if ivs[a].l != ivs[b].l {
			return ivs[a].l < ivs[b].l
		}
		return ivs[a].r < ivs[b].r
	})

	merged := make([]iv, 0, n)
	if n > 0 {
		cur := ivs[0]
		for i := 1; i < n; i++ {
			nx := ivs[i]
			if nx.l <= cur.r {
				if nx.r > cur.r {
					cur.r = nx.r
				}
			} else {
				merged = append(merged, cur)
				cur = nx
			}
		}
		merged = append(merged, cur)
	}

	var total int64
	for _, m := range merged {
		total += m.r - m.l
	}

	w.WriteString(strconv.Itoa(len(merged)))
	w.WriteString("\n")
	for _, m := range merged {
		w.WriteString(strconv.FormatInt(m.l, 10))
		w.WriteString(" ")
		w.WriteString(strconv.FormatInt(m.r, 10))
		w.WriteString("\n")
	}
	w.WriteString(strconv.FormatInt(total, 10))
	w.WriteString("\n")
}
```