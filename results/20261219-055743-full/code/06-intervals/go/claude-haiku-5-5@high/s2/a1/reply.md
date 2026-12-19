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
			c, err = reader.ReadByte()
		} else if c == '+' {
			c, err = reader.ReadByte()
		}
		for err == nil && c >= '0' && c <= '9' {
			n = n*10 + int64(c-'0')
			c, err = reader.ReadByte()
		}
		if neg {
			n = -n
		}
		return n, true
	}

	nv, ok := readInt()
	if !ok {
		writer.WriteString("0\n0\n")
		return
	}
	n := int(nv)

	type iv struct{ l, r int64 }
	ivs := make([]iv, 0, n)
	for i := 0; i < n; i++ {
		l, ok1 := readInt()
		r, ok2 := readInt()
		if !ok1 || !ok2 {
			break
		}
		ivs = append(ivs, iv{l, r})
	}

	sort.Slice(ivs, func(a, b int) bool {
		if ivs[a].l != ivs[b].l {
			return ivs[a].l < ivs[b].l
		}
		return ivs[a].r < ivs[b].r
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