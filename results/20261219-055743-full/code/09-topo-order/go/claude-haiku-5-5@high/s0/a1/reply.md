This is Kahn's algorithm with a min-heap. Tasks with zero remaining in-degree sit in the heap, and the smallest one is always taken next, which gives the lexicographically smallest order. If fewer than `n` tasks get output, a cycle exists (a self-loop `a = b` is caught this way too, since that task never reaches in-degree zero).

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
	for c == ' ' || c == '\n' || c == '\r' {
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

func main() {
	reader = bufio.NewReaderSize(os.Stdin, 1<<20)
	writer := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer writer.Flush()

	n := readInt()
	m := readInt()
	as := make([]int, m)
	bs := make([]int, m)
	indeg := make([]int, n+1)
	outdeg := make([]int, n+2)
	for i := 0; i < m; i++ {
		a := readInt()
		b := readInt()
		as[i] = a
		bs[i] = b
		outdeg[a]++
		indeg[b]++
	}
	// CSR adjacency
	start := make([]int, n+2)
	for v := 1; v <= n; v++ {
		start[v+1] = start[v] + outdeg[v]
	}
	pos := make([]int, n+2)
	copy(pos, start)
	adj := make([]int, m)
	for i := 0; i < m; i++ {
		a := as[i]
		adj[pos[a]] = bs[i]
		pos[a]++
	}

	// min-heap
	heap := make([]int, 0, n)
	push := func(x int) {
		heap = append(heap, x)
		i := len(heap) - 1
		for i > 0 {
			p := (i - 1) / 2
			if heap[p] <= heap[i] {
				break
			}
			heap[p], heap[i] = heap[i], heap[p]
			i = p
		}
	}
	pop := func() int {
		top := heap[0]
		last := len(heap) - 1
		heap[0] = heap[last]
		heap = heap[:last]
		i := 0
		for {
			l := 2*i + 1
			if l >= len(heap) {
				break
			}
			s := l
			if r := l + 1; r < len(heap) && heap[r] < heap[l] {
				s = r
			}
			if heap[i] <= heap[s] {
				break
			}
			heap[i], heap[s] = heap[s], heap[i]
			i = s
		}
		return top
	}

	for v := 1; v <= n; v++ {
		if indeg[v] == 0 {
			push(v)
		}
	}

	result := make([]int, 0, n)
	for len(heap) > 0 {
		v := pop()
		result = append(result, v)
		for j := start[v]; j < start[v+1]; j++ {
			w := adj[j]
			indeg[w]--
			if indeg[w] == 0 {
				push(w)
			}
		}
	}

	if len(result) < n {
		writer.WriteString("CYCLE\n")
		return
	}
	buf := make([]byte, 0, n*7)
	for i, v := range result {
		if i > 0 {
			buf = append(buf, ' ')
		}
		buf = strconv.AppendInt(buf, int64(v), 10)
	}
	buf = append(buf, '\n')
	writer.Write(buf)
}
```