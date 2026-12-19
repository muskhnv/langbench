package main

import (
	"bufio"
	"os"
	"strconv"
)

// reader is a minimal whitespace-separated token scanner over stdin.
type reader struct{ r *bufio.Reader }

func (in *reader) token(buf []byte) []byte {
	buf = buf[:0]
	c, err := in.r.ReadByte()
	for err == nil && (c == ' ' || c == '\n' || c == '\t' || c == '\r') {
		c, err = in.r.ReadByte()
	}
	for err == nil && c != ' ' && c != '\n' && c != '\t' && c != '\r' {
		buf = append(buf, c)
		c, err = in.r.ReadByte()
	}
	return buf
}

func (in *reader) int64() int64 {
	var tmp [24]byte
	v, err := strconv.ParseInt(string(in.token(tmp[:0])), 10, 64)
	if err != nil {
		panic(err)
	}
	return v
}

// The cache is an intrusive doubly linked list over slices, indexed by slot.
// Slot 0 is the sentinel: next[0] is the most recent, prev[0] the least recent.
type lru struct {
	key, val   []int64
	prev, next []int32
	index      map[int64]int32
}

func (c *lru) unlink(s int32) {
	c.next[c.prev[s]] = c.next[s]
	c.prev[c.next[s]] = c.prev[s]
}

func (c *lru) pushFront(s int32) {
	c.prev[s] = 0
	c.next[s] = c.next[0]
	c.prev[c.next[0]] = s
	c.next[0] = s
}

func main() {
	in := &reader{bufio.NewReaderSize(os.Stdin, 1<<16)}
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()

	capacity := int(in.int64())
	q := int(in.int64())

	n := capacity + 1
	c := &lru{
		key:   make([]int64, n),
		val:   make([]int64, n),
		prev:  make([]int32, n),
		next:  make([]int32, n),
		index: make(map[int64]int32, capacity),
	}
	used := int32(0) // slots 1..used are allocated

	var cmd [8]byte
	var num [24]byte
	for ; q > 0; q-- {
		op := in.token(cmd[:0])
		k := in.int64()
		if string(op) == "PUT" {
			v := in.int64()
			if s, ok := c.index[k]; ok {
				c.val[s] = v
				c.unlink(s)
				c.pushFront(s)
				continue
			}
			var s int32
			if len(c.index) >= capacity {
				s = c.prev[0] // least recently used: reuse its slot
				c.unlink(s)
				delete(c.index, c.key[s])
				out.WriteString("EVICT ")
				out.Write(strconv.AppendInt(num[:0], c.key[s], 10))
				out.WriteByte('\n')
			} else {
				used++
				s = used
			}
			c.key[s], c.val[s] = k, v
			c.index[k] = s
			c.pushFront(s)
		} else {
			if s, ok := c.index[k]; ok {
				c.unlink(s)
				c.pushFront(s)
				out.Write(strconv.AppendInt(num[:0], c.val[s], 10))
				out.WriteByte('\n')
			} else {
				out.WriteString("NONE\n")
			}
		}
	}

	out.WriteString("STATE")
	for s := c.next[0]; s != 0; s = c.next[s] {
		out.WriteByte(' ')
		out.Write(strconv.AppendInt(num[:0], c.key[s], 10))
	}
	out.WriteByte('\n')
}
