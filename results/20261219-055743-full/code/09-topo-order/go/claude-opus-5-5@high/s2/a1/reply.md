This is Kahn's algorithm with a min-heap in place of a plain queue:

1. Read all edges `a → b` and increase the in-degree of `b` for each one. Duplicate edges are fine: each copy adds to the in-degree and is removed again when `a` is processed. A self-loop `a → a` means `a` can never reach in-degree 0, so it is reported as a cycle.
2. Push every task with in-degree 0 into a min-heap.
3. Repeatedly pop the smallest available task and append it to the order. For each of its outgoing edges, decrement the target's in-degree and push the target once it reaches 0.
4. If the order ends up with fewer than `n` tasks, some tasks were never freed, so print `CYCLE`.

Always taking the smallest available task gives the lexicographically smallest order, because any task free at that moment can legally go next.

The adjacency lists are stored in CSR form (one offsets array plus one flat target array) to keep memory and allocations low. Input is read with a fast byte scanner.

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
		for j := start[u]; j < start[u+1]; j++ {
			v := adj[j]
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