package main

import (
	"bufio"
	"cmp"
	"os"
	"slices"
	"strconv"
)

type interval struct{ l, r int64 }

func main() {
	sc := bufio.NewScanner(bufio.NewReaderSize(os.Stdin, 1<<16))
	sc.Split(bufio.ScanWords)
	next := func() int64 {
		if !sc.Scan() {
			panic("unexpected end of input")
		}
		v, err := strconv.ParseInt(sc.Text(), 10, 64)
		if err != nil {
			panic(err)
		}
		return v
	}

	n := int(next())
	ivs := make([]interval, n)
	for i := range ivs {
		ivs[i].l = next()
		ivs[i].r = next()
	}
	slices.SortFunc(ivs, func(a, b interval) int {
		if c := cmp.Compare(a.l, b.l); c != 0 {
			return c
		}
		return cmp.Compare(a.r, b.r)
	})

	merged := ivs[:0] // merge in place
	for _, iv := range ivs {
		if last := len(merged) - 1; last >= 0 && iv.l <= merged[last].r {
			merged[last].r = max(merged[last].r, iv.r)
		} else {
			merged = append(merged, iv)
		}
	}

	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	buf := make([]byte, 0, 48)
	out.Write(strconv.AppendInt(buf[:0], int64(len(merged)), 10))
	out.WriteByte('\n')
	var total int64 // at most 2*10^18, fits in int64
	for _, iv := range merged {
		b := strconv.AppendInt(buf[:0], iv.l, 10)
		b = append(b, ' ')
		b = strconv.AppendInt(b, iv.r, 10)
		b = append(b, '\n')
		out.Write(b)
		total += iv.r - iv.l
	}
	out.Write(strconv.AppendInt(buf[:0], total, 10))
	out.WriteByte('\n')
}
