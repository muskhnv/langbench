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

	readInt := func() int64 {
		n := int64(0)
		c, _ := reader.ReadByte()
		for c == ' ' || c == '\n' || c == '\r' || c == '\t' {
			c, _ = reader.ReadByte()
		}
		neg := false
		if c == '-' {
			neg = true
			c, _ = reader.ReadByte()
		}
		for c >= '0' && c <= '9' {
			n = n*10 + int64(c-'0')
			c, _ = reader.ReadByte()
		}
		if neg {
			return -n
		}
		return n
	}

	n := int(readInt())
	type iv struct{ l, r int64 }
	a := make([]iv, n)
	for i := 0; i < n; i++ {
		a[i].l = readInt()
		a[i].r = readInt()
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
		writer.WriteString(strconv.FormatInt(x.l, 10))
		writer.WriteByte(' ')
		writer.WriteString(strconv.FormatInt(x.r, 10))
		writer.WriteByte('\n')
		total += x.r - x.l
	}
	writer.WriteString(strconv.FormatInt(total, 10))
	writer.WriteByte('\n')
}
