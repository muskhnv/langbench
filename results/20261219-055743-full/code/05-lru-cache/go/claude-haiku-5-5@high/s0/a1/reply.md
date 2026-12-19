## Approach

The cache is an LRU list backed by arrays and a hash map:

- **Node storage:** `C+1` preallocated slots in parallel arrays (`keys`, `vals`, `prev`, `next`). Slot 0 is a circular sentinel, so `next[0]` is the most recently used node and `prev[0]` is the least recently used.
- **Index map:** `map[int64]int32` maps each cached key to its node slot, giving O(1) lookup.
- **PUT:** if the key exists, update its value and move it to the front. Otherwise, if the cache is full, unlink the tail node, print `EVICT <key>`, and reuse its slot. Insert the new node at the front.
- **GET:** if the key exists, print its value and move it to the front. Otherwise print `NONE`.
- **STATE:** walk from the front to the sentinel and print the keys.
- **I/O:** read all of stdin, parse tokens by hand, and write through a buffered writer.

Every operation is O(1) apart from the final O(C) state walk, so the total work is linear in the input size.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

func main() {
	data, _ := io.ReadAll(os.Stdin)
	pos := 0
	n := len(data)

	nextToken := func() []byte {
		for pos < n && (data[pos] == ' ' || data[pos] == '\n' || data[pos] == '\r' || data[pos] == '\t') {
			pos++
		}
		start := pos
		for pos < n && !(data[pos] == ' ' || data[pos] == '\n' || data[pos] == '\r' || data[pos] == '\t') {
			pos++
		}
		return data[start:pos]
	}
	nextInt := func() int64 {
		t := nextToken()
		neg := false
		i := 0
		if len(t) > 0 && (t[0] == '-' || t[0] == '+') {
			neg = t[0] == '-'
			i = 1
		}
		var v int64
		for ; i < len(t); i++ {
			v = v*10 + int64(t[i]-'0')
		}
		if neg {
			return -v
		}
		return v
	}

	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()

	C := int(nextInt())
	Q := int(nextInt())

	keys := make([]int64, C+1)
	vals := make([]int64, C+1)
	prev := make([]int32, C+1)
	next := make([]int32, C+1)
	index := make(map[int64]int32, C)
	size := 0
	var free []int32 // not used beyond sequential allocation
	nextFree := int32(1)
	_ = free

	remove := func(i int32) {
		p := prev[i]
		nx := next[i]
		next[p] = nx
		prev[nx] = p
	}
	pushFront := func(i int32) {
		nx := next[0]
		next[i] = nx
		prev[i] = 0
		prev[nx] = i
		next[0] = i
	}

	buf := make([]byte, 0, 64)
	for q := 0; q < Q; q++ {
		op := nextToken()
		if len(op) == 0 {
			break
		}
		if op[0] == 'P' {
			k := nextInt()
			v := nextInt()
			if idx, ok := index[k]; ok {
				vals[idx] = v
				remove(idx)
				pushFront(idx)
			} else {
				var idx int32
				if size >= C {
					t := prev[0]
					remove(t)
					delete(index, keys[t])
					buf = buf[:0]
					buf = append(buf, "EVICT "...)
					buf = strconv.AppendInt(buf, keys[t], 10)
					buf = append(buf, '\n')
					w.Write(buf)
					idx = t
				} else {
					idx = nextFree
					nextFree++
					size++
				}
				keys[idx] = k
				vals[idx] = v
				index[k] = idx
				pushFront(idx)
			}
		} else {
			k := nextInt()
			if idx, ok := index[k]; ok {
				buf = buf[:0]
				buf = strconv.AppendInt(buf, vals[idx], 10)
				buf = append(buf, '\n')
				w.Write(buf)
				remove(idx)
				pushFront(idx)
			} else {
				w.WriteString("NONE\n")
			}
		}
	}

	buf = buf[:0]
	buf = append(buf, "STATE"...)
	for i := next[0]; i != 0; i = next[i] {
		buf = append(buf, ' ')
		buf = strconv.AppendInt(buf, keys[i], 10)
	}
	buf = append(buf, '\n')
	w.Write(buf)
}
```