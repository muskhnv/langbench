Approach: keep the keys in a doubly linked list ordered from most to least recently used, and keep a map from key to list node so each operation takes O(1).

- **Storage:** the list lives in index-based slices (`prev`, `next`, `key`, `val`) with a sentinel at index 0. This avoids pointer allocations. Since at most C keys are ever in the cache, at most C+1 slots are needed.
- **GET k:** if `k` is present, print its value, unlink its node and re-insert it at the front. Otherwise print `NONE`.
- **PUT k v, key present:** overwrite the value and move the node to the front.
- **PUT k v, key absent:** if the cache is full, take the last node, print `EVICT <key>`, delete it from the map and reuse its slot. Otherwise allocate the next free slot. Then fill the slot and insert it at the front.
- **Input:** read with a fast byte reader that parses words and signed integers. The operation is identified by its first letter (`P` or `G`).
- **Output:** written through a buffered writer.
- **Final line:** print `STATE`, then the keys by walking from the front of the list to the back. If the cache is empty, only `STATE` is printed.

```go
package main

import (
	"bufio"
	"os"
	"strconv"
)

var rd *bufio.Reader

func skip() byte {
	for {
		c, err := rd.ReadByte()
		if err != nil {
			return 0
		}
		if c != ' ' && c != '\n' && c != '\r' && c != '\t' {
			return c
		}
	}
}

func readWord() byte {
	c := skip()
	first := c
	for {
		c2, err := rd.ReadByte()
		if err != nil || c2 == ' ' || c2 == '\n' || c2 == '\r' || c2 == '\t' {
			break
		}
	}
	_ = c
	return first
}

func readInt() int64 {
	c := skip()
	neg := false
	if c == '-' {
		neg = true
		c, _ = rd.ReadByte()
	} else if c == '+' {
		c, _ = rd.ReadByte()
	}
	var n int64
	for c >= '0' && c <= '9' {
		n = n*10 + int64(c-'0')
		var err error
		c, err = rd.ReadByte()
		if err != nil {
			break
		}
	}
	if neg {
		return -n
	}
	return n
}

func main() {
	rd = bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	C := int(readInt())
	Q := int(readInt())
	n := C + 1
	prev := make([]int32, n)
	next := make([]int32, n)
	keys := make([]int64, n)
	vals := make([]int64, n)
	prev[0], next[0] = 0, 0
	m := make(map[int64]int32, C)
	used := 0
	unlink := func(i int32) {
		next[prev[i]] = next[i]
		prev[next[i]] = prev[i]
	}
	pushFront := func(i int32) {
		next[i] = next[0]
		prev[i] = 0
		prev[next[0]] = i
		next[0] = i
	}
	buf := make([]byte, 0, 32)
	for q := 0; q < Q; q++ {
		op := readWord()
		if op == 'P' {
			k := readInt()
			v := readInt()
			if i, ok := m[k]; ok {
				vals[i] = v
				unlink(i)
				pushFront(i)
				continue
			}
			var i int32
			if used == C {
				i = prev[0]
				unlink(i)
				delete(m, keys[i])
				buf = buf[:0]
				buf = append(buf, "EVICT "...)
				buf = strconv.AppendInt(buf, keys[i], 10)
				buf = append(buf, '\n')
				w.Write(buf)
			} else {
				used++
				i = int32(used)
			}
			keys[i] = k
			vals[i] = v
			m[k] = i
			pushFront(i)
		} else {
			k := readInt()
			if i, ok := m[k]; ok {
				buf = strconv.AppendInt(buf[:0], vals[i], 10)
				buf = append(buf, '\n')
				w.Write(buf)
				unlink(i)
				pushFront(i)
			} else {
				w.WriteString("NONE\n")
			}
		}
	}
	w.WriteString("STATE")
	for i := next[0]; i != 0; i = next[i] {
		buf = buf[:0]
		buf = append(buf, ' ')
		buf = strconv.AppendInt(buf, keys[i], 10)
		w.Write(buf)
	}
	w.WriteString("\n")
}
```