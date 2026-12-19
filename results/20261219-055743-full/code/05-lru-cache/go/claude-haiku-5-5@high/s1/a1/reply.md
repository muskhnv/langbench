This uses a map from key to node index, plus a circular doubly linked list with a sentinel at index 0 for recency order. Each operation is O(1), and evicted nodes are reused in place.

```go
package main

import (
	"bufio"
	"os"
	"strconv"
)

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	sc.Split(bufio.ScanWords)

	next := func() []byte {
		if !sc.Scan() {
			return nil
		}
		return sc.Bytes()
	}
	atoi := func(b []byte) int64 {
		v, _ := strconv.ParseInt(string(b), 10, 64)
		return v
	}

	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()

	C := int(atoi(next()))
	Q := int(atoi(next()))

	key := make([]int64, C+1)
	val := make([]int64, C+1)
	prv := make([]int32, C+1)
	nxt := make([]int32, C+1)
	m := make(map[int64]int32, C)
	cnt := 0
	buf := make([]byte, 0, 64)

	unlink := func(i int32) {
		nxt[prv[i]] = nxt[i]
		prv[nxt[i]] = prv[i]
	}
	linkFront := func(i int32) {
		p := nxt[0]
		nxt[i] = p
		prv[i] = 0
		prv[p] = i
		nxt[0] = i
	}

	for i := 0; i < Q; i++ {
		op := next()
		if op == nil {
			break
		}
		if op[0] == 'P' {
			k := atoi(next())
			v := atoi(next())
			if idx, ok := m[k]; ok {
				val[idx] = v
				unlink(idx)
				linkFront(idx)
			} else {
				var idx int32
				if cnt == C {
					idx = prv[0]
					buf = buf[:0]
					buf = append(buf, "EVICT "...)
					buf = strconv.AppendInt(buf, key[idx], 10)
					buf = append(buf, '\n')
					w.Write(buf)
					delete(m, key[idx])
					unlink(idx)
				} else {
					cnt++
					idx = int32(cnt)
				}
				key[idx] = k
				val[idx] = v
				m[k] = idx
				linkFront(idx)
			}
		} else {
			k := atoi(next())
			if idx, ok := m[k]; ok {
				buf = buf[:0]
				buf = strconv.AppendInt(buf, val[idx], 10)
				buf = append(buf, '\n')
				w.Write(buf)
				unlink(idx)
				linkFront(idx)
			} else {
				w.WriteString("NONE\n")
			}
		}
	}

	w.WriteString("STATE")
	for p := nxt[0]; p != 0; p = nxt[p] {
		w.WriteByte(' ')
		buf = buf[:0]
		buf = strconv.AppendInt(buf, key[p], 10)
		w.Write(buf)
	}
	w.WriteByte('\n')
}
```