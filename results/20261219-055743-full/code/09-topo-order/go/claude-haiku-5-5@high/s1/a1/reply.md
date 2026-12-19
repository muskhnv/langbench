This is Kahn's topological sort with a min-heap. Whenever several tasks have no remaining prerequisites, the smallest-numbered one is taken first, which gives the lexicographically smallest order. If some tasks never become available (for example through a cycle or a self-loop `a = b`), the program prints `CYCLE`. I have not compiled or run it.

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

var heap []int

func push(x int) {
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

func pop() int {
	top := heap[0]
	last := len(heap) - 1
	heap[0] = heap[last]
	heap = heap[:last]
	i := 0
	n := len(heap)
	for {
		l := 2*i + 1
		if l >= n {
			break
		}
		s := l
		r := l + 1
		if r < n && heap[r] < heap[l] {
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
		indeg[b]++
		outdeg[a]++
	}
	// CSR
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
	heap = make([]int, 0, n)
	for v := 1; v <= n; v++ {
		if indeg[v] == 0 {
			push(v)
		}
	}
	res := make([]int, 0, n)
	for len(heap) > 0 {
		v := pop()
		res = append(res, v)
		for j := start[v]; j < start[v+1]; j++ {
			w := adj[j]
			indeg[w]--
			if indeg[w] == 0 {
				push(w)
			}
		}
	}
	if len(res) < n {
		writer.WriteString("CYCLE\n")
		return
	}
	buf := make([]byte, 0, n*7+2)
	for i, v := range res {
		if i > 0 {
			buf = append(buf, ' ')
		}
		buf = strconv.AppendInt(buf, int64(v), 10)
	}
	buf = append(buf, '\n')
	writer.Write(buf)
}
```