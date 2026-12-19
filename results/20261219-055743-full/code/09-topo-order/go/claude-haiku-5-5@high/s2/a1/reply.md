This uses Kahn's algorithm with a min-heap. Each task with zero remaining in-degree is pushed onto the heap, and the smallest one is always emitted next, which gives the lexicographically smallest order. If fewer than `n` tasks get emitted, a cycle exists and the program prints `CYCLE`. A self-loop `a = b` never reaches in-degree zero, so it is caught by the same check. Input is read with a buffered byte scanner and output is built with `strconv.AppendInt`, so the program stays fast at the maximum size.

```go
package main

import (
	"bufio"
	"os"
	"strconv"
)

var reader *bufio.Reader

func readInt() int {
	n := 0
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
		n = n*10 + int(c-'0')
		c, _ = reader.ReadByte()
	}
	if neg {
		return -n
	}
	return n
}

// min-heap of ints
type minHeap struct {
	data []int
}

func (h *minHeap) push(x int) {
	h.data = append(h.data, x)
	i := len(h.data) - 1
	for i > 0 {
		p := (i - 1) / 2
		if h.data[p] <= h.data[i] {
			break
		}
		h.data[p], h.data[i] = h.data[i], h.data[p]
		i = p
	}
}

func (h *minHeap) pop() int {
	top := h.data[0]
	last := len(h.data) - 1
	h.data[0] = h.data[last]
	h.data = h.data[:last]
	i := 0
	n := len(h.data)
	for {
		l := 2*i + 1
		if l >= n {
			break
		}
		s := l
		r := l + 1
		if r < n && h.data[r] < h.data[l] {
			s = r
		}
		if h.data[i] <= h.data[s] {
			break
		}
		h.data[i], h.data[s] = h.data[s], h.data[i]
		i = s
	}
	return top
}

func main() {
	reader = bufio.NewReaderSize(os.Stdin, 1<<20)
	writer := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer writer.Flush()

	n := readInt()
	m := readInt()

	as := make([]int, m)
	bs := make([]int, m)
	indeg := make([]int, n+1)
	outCnt := make([]int, n+2)
	for i := 0; i < m; i++ {
		a := readInt()
		b := readInt()
		as[i] = a
		bs[i] = b
		indeg[b]++
		outCnt[a]++
	}
	// CSR adjacency
	start := make([]int, n+2)
	for v := 1; v <= n; v++ {
		start[v+1] = start[v] + outCnt[v]
	}
	pos := make([]int, n+2)
	copy(pos, start)
	adj := make([]int, m)
	for i := 0; i < m; i++ {
		adj[pos[as[i]]] = bs[i]
		pos[as[i]]++
	}

	h := &minHeap{data: make([]int, 0, n)}
	for v := 1; v <= n; v++ {
		if indeg[v] == 0 {
			h.push(v)
		}
	}
	order := make([]int, 0, n)
	for len(h.data) > 0 {
		u := h.pop()
		order = append(order, u)
		for j := start[u]; j < start[u+1]; j++ {
			w := adj[j]
			indeg[w]--
			if indeg[w] == 0 {
				h.push(w)
			}
		}
	}

	if len(order) < n {
		writer.WriteString("CYCLE\n")
		return
	}
	buf := make([]byte, 0, n*7+2)
	for i, v := range order {
		if i > 0 {
			buf = append(buf, ' ')
		}
		buf = strconv.AppendInt(buf, int64(v), 10)
	}
	buf = append(buf, '\n')
	writer.Write(buf)
}
```