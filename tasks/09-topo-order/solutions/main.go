package main

import (
	"bufio"
	"os"
	"strconv"
)

// minHeap is a binary min-heap of task numbers.
type minHeap []int32

func (h *minHeap) push(v int32) {
	a := append(*h, v)
	i := len(a) - 1
	for i > 0 {
		p := (i - 1) / 2
		if a[p] <= a[i] {
			break
		}
		a[p], a[i] = a[i], a[p]
		i = p
	}
	*h = a
}

func (h *minHeap) pop() int32 {
	a := *h
	top := a[0]
	last := len(a) - 1
	a[0] = a[last]
	a = a[:last]
	for i := 0; ; {
		l, small := 2*i+1, i
		if l < len(a) && a[l] < a[small] {
			small = l
		}
		if r := l + 1; r < len(a) && a[r] < a[small] {
			small = r
		}
		if small == i {
			break
		}
		a[i], a[small] = a[small], a[i]
		i = small
	}
	*h = a
	return top
}

func main() {
	sc := bufio.NewScanner(bufio.NewReaderSize(os.Stdin, 1<<16))
	sc.Split(bufio.ScanWords)
	next := func() int {
		if !sc.Scan() {
			panic("unexpected end of input")
		}
		v, err := strconv.Atoi(sc.Text())
		if err != nil {
			panic(err)
		}
		return v
	}

	n, m := next(), next()
	from := make([]int32, m)
	to := make([]int32, m)
	indeg := make([]int32, n+1)
	start := make([]int32, n+2) // CSR adjacency: edges of v are adj[start[v]:start[v+1]]
	for i := 0; i < m; i++ {
		from[i], to[i] = int32(next()), int32(next())
		indeg[to[i]]++
		start[from[i]+1]++
	}
	for v := 1; v <= n+1; v++ {
		start[v] += start[v-1]
	}
	adj := make([]int32, m)
	fill := append([]int32(nil), start...)
	for i := 0; i < m; i++ {
		adj[fill[from[i]]] = to[i]
		fill[from[i]]++
	}

	h := make(minHeap, 0, n)
	for v := 1; v <= n; v++ {
		if indeg[v] == 0 {
			h.push(int32(v))
		}
	}
	order := make([]int32, 0, n)
	for len(h) > 0 {
		v := h.pop()
		order = append(order, v)
		for _, u := range adj[start[v]:start[v+1]] {
			indeg[u]--
			if indeg[u] == 0 {
				h.push(u)
			}
		}
	}

	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()
	if len(order) < n {
		out.WriteString("CYCLE\n")
		return
	}
	buf := make([]byte, 0, 16)
	for i, v := range order {
		buf = buf[:0]
		if i > 0 {
			buf = append(buf, ' ')
		}
		out.Write(strconv.AppendInt(buf, int64(v), 10))
	}
	out.WriteByte('\n')
}
