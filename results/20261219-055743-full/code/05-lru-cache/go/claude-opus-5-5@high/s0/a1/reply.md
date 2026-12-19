Approach: keep the keys in a doubly linked list ordered by recency, and a map from key to list node. Each `PUT` and `GET` is then O(1) expected.

- **Storage:** nodes live in index-based arrays (`prev`, `next`, `key`, `val`) instead of separately allocated structs. Index 0 is a sentinel whose `next` is the most recently used node and whose `prev` is the least recently used node.
- **Slot reuse:** when the cache is full, the evicted node's slot is reused for the new key. At most `C` slots exist, so the arrays can be sized to `C+1` up front.
- **Map:** `map[int64]int32`, pre-sized to `min(C, Q)`.
- **Input:** a custom byte scanner over a large buffered reader. It reads a word, looks at its first character (`P` or `G`), and parses integers that may be negative.
- **Output:** a buffered writer using `strconv.AppendInt`.
- **Edge case:** if `C ≥ 1` and the cache is full, the LRU node always exists, so eviction is always valid.

```go
package main

import (
	"bufio"
	"os"
	"strconv"
)

var rd *bufio.Reader

func readByte() byte {
	b, err := rd.ReadByte()
	if err != nil {
		return 0
	}
	return b
}

func skip() byte {
	b := readByte()
	for b == ' ' || b == '\n' || b == '\r' || b == '\t' {
		b = readByte()
	}
	return b
}

func readInt() int64 {
	b := skip()
	neg := false
	if b == '-' {
		neg = true
		b = readByte()
	} else if b == '+' {
		b = readByte()
	}
	var n int64
	for b >= '0' && b <= '9' {
		n = n*10 + int64(b-'0')
		b = readByte()
	}
	if neg {
		return -n
	}
	return n
}

// readWord returns first char of word and consumes rest
func readWord() byte {
	b := skip()
	f := b
	for b != ' ' && b != '\n' && b != '\r' && b != '\t' && b != 0 {
		b = readByte()
	}
	return f
}

func main() {
	rd = bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	C := int(readInt())
	Q := int(readInt())
	prev := make([]int32, C+1)
	next := make([]int32, C+1)
	keys := make([]int64, C+1)
	vals := make([]int64, C+1)
	hint := C
	if Q < hint {
		hint = Q
	}
	m := make(map[int64]int32, hint)
	cnt := 0
	unlink := func(i int32) {
		p, n := prev[i], next[i]
		next[p] = n
		prev[n] = p
	}
	pushFront := func(i int32) {
		n := next[0]
		next[i] = n
		prev[i] = 0
		prev[n] = i
		next[0] = i
	}
	buf := make([]byte, 0, 32)
	for q := 0; q < Q; q++ {
		c := readWord()
		if c == 'P' {
			k := readInt()
			v := readInt()
			if i, ok := m[k]; ok {
				vals[i] = v
				unlink(i)
				pushFront(i)
				continue
			}
			var i int32
			if cnt == C {
				i = prev[0]
				unlink(i)
				delete(m, keys[i])
				buf = buf[:0]
				buf = append(buf, "EVICT "...)
				buf = strconv.AppendInt(buf, keys[i], 10)
				buf = append(buf, '\n')
				w.Write(buf)
			} else {
				cnt++
				i = int32(cnt)
			}
			keys[i] = k
			vals[i] = v
			m[k] = i
			pushFront(i)
		} else {
			k := readInt()
			if i, ok := m[k]; ok {
				buf = buf[:0]
				buf = strconv.AppendInt(buf, vals[i], 10)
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