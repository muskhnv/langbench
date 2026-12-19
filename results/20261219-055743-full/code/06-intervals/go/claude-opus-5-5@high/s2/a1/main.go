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
