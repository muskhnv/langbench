Use Kahn's algorithm with a min-heap: always output the smallest task that currently has no unfinished dependencies. That greedy choice gives the lexicographically smallest order.

- **Duplicate constraints:** keep each repeated edge. It adds 1 to the in-degree and is removed once, so counts stay consistent.
- **Self-loop `a a`:** task `a` gets in-degree from itself that never drops to zero. It is never output, so the result is `CYCLE`.
- **Cycle detection:** if fewer than `n` tasks are output, print `CYCLE`.

Implementation notes:
- The adjacency list is stored in CSR form (offset array plus flat target array) to keep memory and allocation low.
- The min-heap is hand-written over an `int32` slice.
- Input is read with a fast buffered reader and output goes through a buffered writer.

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
	start := make([]int32, n+2)
	indeg := make([]int32, n+1)
	for i := 0; i < m; i++ {
		a := readInt()
		b := readInt()
		as[i] = int32(a)
		bs[i] = int32(b)
		start[a+1]++
		indeg[b]++
	}
	for i := 1; i <= n+1; i++ {
		start[i] += start[i-1]
	}
	adj := make([]int32, m)
	pos := make([]int32, n+1)
	copy(pos, start[:n+1])
	for i := 0; i < m; i++ {
		a := as[i]
		adj[pos[a]] = bs[i]
		pos[a]++
	}
	heap := make([]int32, 0, n)
	push := func(x int32) {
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
	pop := func() int32 {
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
			if l+1 < len(heap) && heap[l+1] < heap[l] {
				s = l + 1
			}
			if heap[i] <= heap[s] {
				break
			}
			heap[i], heap[s] = heap[s], heap[i]
			i = s
		}
		return top
	}
	for i := 1; i <= n; i++ {
		if indeg[i] == 0 {
			push(int32(i))
		}
	}
	order := make([]int32, 0, n)
	for len(heap) > 0 {
		u := pop()
		order = append(order, u)
		for k := start[u]; k < start[u+1]; k++ {
			v := adj[k]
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
	for i, x := range order {
		if i > 0 {
			w.WriteByte(' ')
		}
		buf = strconv.AppendInt(buf[:0], int64(x), 10)
		w.Write(buf)
	}
	w.WriteByte('\n')
}
```