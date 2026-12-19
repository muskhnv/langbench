Use Kahn's algorithm with a min-heap so the smallest available task is always taken next.

1. Read the input with a fast byte reader.
2. Store edges in CSR arrays (head offsets plus a flat adjacency list) and count in-degrees. Duplicate edges are fine: each copy adds one to the in-degree and is removed once.
3. A self-loop `a a` gives task `a` an in-degree that never reaches zero. So it never enters the heap, fewer than `n` tasks are output, and the program correctly reports `CYCLE`.
4. Push every task with in-degree 0 into a hand-written binary min-heap. Repeatedly pop the smallest task, append it to the order, and decrement its successors, pushing any that reach in-degree 0.
5. If the order has fewer than `n` tasks, print `CYCLE`. Otherwise print the order through a buffered writer.

Total time is O((n + m) log n).

```go
package main

import (
	"bufio"
	"os"
	"strconv"
)

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	readInt := func() int {
		n := 0
		c, _ := reader.ReadByte()
		for c == ' ' || c == '\n' || c == '\r' {
			c, _ = reader.ReadByte()
		}
		for c >= '0' && c <= '9' {
			n = n*10 + int(c-'0')
			c, _ = reader.ReadByte()
		}
		return n
	}
	n := readInt()
	m := readInt()
	as := make([]int32, m)
	bs := make([]int32, m)
	head := make([]int32, n+2)
	indeg := make([]int32, n+1)
	for i := 0; i < m; i++ {
		a := readInt()
		b := readInt()
		as[i] = int32(a)
		bs[i] = int32(b)
		head[a+1]++
		indeg[b]++
	}
	for i := 1; i <= n+1; i++ {
		head[i] += head[i-1]
	}
	adj := make([]int32, m)
	pos := make([]int32, n+1)
	copy(pos, head[:n+1])
	for i := 0; i < m; i++ {
		a := as[i]
		adj[pos[a]] = bs[i]
		pos[a]++
	}
	// min-heap
	h := make([]int32, 0, n)
	push := func(x int32) {
		h = append(h, x)
		i := len(h) - 1
		for i > 0 {
			p := (i - 1) / 2
			if h[p] <= h[i] {
				break
			}
			h[p], h[i] = h[i], h[p]
			i = p
		}
	}
	pop := func() int32 {
		r := h[0]
		last := len(h) - 1
		h[0] = h[last]
		h = h[:last]
		i := 0
		for {
			l := 2*i + 1
			if l >= len(h) {
				break
			}
			s := l
			if l+1 < len(h) && h[l+1] < h[l] {
				s = l + 1
			}
			if h[i] <= h[s] {
				break
			}
			h[i], h[s] = h[s], h[i]
			i = s
		}
		return r
	}
	for i := 1; i <= n; i++ {
		if indeg[i] == 0 {
			push(int32(i))
		}
	}
	order := make([]int32, 0, n)
	for len(h) > 0 {
		u := pop()
		order = append(order, u)
		for e := head[u]; e < head[u+1]; e++ {
			v := adj[e]
			indeg[v]--
			if indeg[v] == 0 {
				push(v)
			}
		}
	}
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	if len(order) < n {
		w.WriteString("CYCLE\n")
		return
	}
	buf := make([]byte, 0, 16)
	for i, v := range order {
		if i > 0 {
			w.WriteByte(' ')
		}
		buf = strconv.AppendInt(buf[:0], int64(v), 10)
		w.Write(buf)
	}
	w.WriteByte('\n')
}
```