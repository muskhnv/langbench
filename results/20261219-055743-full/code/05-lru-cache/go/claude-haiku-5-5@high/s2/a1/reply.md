This uses a map from key to node index, plus arrays forming a circular doubly linked list with a sentinel at index 0. Every operation is O(1), and input is read in one pass for speed.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

func main() {
	data, _ := io.ReadAll(bufio.NewReaderSize(os.Stdin, 1<<20))
	pos := 0
	n := len(data)

	nextToken := func() []byte {
		for pos < n && data[pos] <= ' ' {
			pos++
		}
		start := pos
		for pos < n && data[pos] > ' ' {
			pos++
		}
		return data[start:pos]
	}
	readInt := func() int64 {
		for pos < n && data[pos] <= ' ' {
			pos++
		}
		neg := false
		if pos < n && data[pos] == '-' {
			neg = true
			pos++
		} else if pos < n && data[pos] == '+' {
			pos++
		}
		var v int64
		for pos < n && data[pos] >= '0' && data[pos] <= '9' {
			v = v*10 + int64(data[pos]-'0')
			pos++
		}
		if neg {
			return -v
		}
		return v
	}

	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()

	C := int(readInt())
	Q := int(readInt())

	// nodes 1..C, sentinel 0
	keys := make([]int64, C+1)
	vals := make([]int64, C+1)
	prev := make([]int32, C+1)
	next := make([]int32, C+1)
	idx := make(map[int64]int32, C)
	size := 0

	remove := func(i int32) {
		next[prev[i]] = next[i]
		prev[next[i]] = prev[i]
	}
	pushFront := func(i int32) {
		next[i] = next[0]
		prev[i] = 0
		prev[next[0]] = i
		next[0] = i
	}

	buf := make([]byte, 0, 64)
	for q := 0; q < Q; q++ {
		op := nextToken()
		if len(op) == 0 {
			break
		}
		if op[0] == 'P' {
			k := readInt()
			v := readInt()
			if i, ok := idx[k]; ok {
				vals[i] = v
				remove(i)
				pushFront(i)
			} else {
				var t int32
				if size == C {
					t = prev[0]
					buf = buf[:0]
					buf = append(buf, "EVICT "...)
					buf = strconv.AppendInt(buf, keys[t], 10)
					buf = append(buf, '\n')
					w.Write(buf)
					delete(idx, keys[t])
					remove(t)
				} else {
					size++
					t = int32(size)
				}
				keys[t] = k
				vals[t] = v
				idx[k] = t
				pushFront(t)
			}
		} else {
			k := readInt()
			if i, ok := idx[k]; ok {
				buf = buf[:0]
				buf = strconv.AppendInt(buf, vals[i], 10)
				buf = append(buf, '\n')
				w.Write(buf)
				remove(i)
				pushFront(i)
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