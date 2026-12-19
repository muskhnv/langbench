package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

type item struct {
	c   byte
	col int
}

func main() {
	r := bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	st := make([]item, 0, 1024)
	for {
		line, err := r.ReadBytes('\n')
		if len(line) == 0 && err != nil {
			break
		}
		hadNL := false
		if len(line) > 0 && line[len(line)-1] == '\n' {
			line = line[:len(line)-1]
			hadNL = true
		}
		if len(line) > 0 && line[len(line)-1] == '\r' {
			line = line[:len(line)-1]
		}
		_ = hadNL
		st = st[:0]
		inStr := false
		strCol := 0
		done := false
		n := len(line)
		for i := 0; i < n; i++ {
			c := line[i]
			if inStr {
				if c == '\\' {
					if i+1 < n {
						i++
					}
				} else if c == '"' {
					inStr = false
				}
				continue
			}
			switch c {
			case '"':
				inStr = true
				strCol = i + 1
			case '(', '[', '{':
				st = append(st, item{c, i + 1})
			case ')', ']', '}':
				var want byte
				switch c {
				case ')':
					want = '('
				case ']':
					want = '['
				case '}':
					want = '{'
				}
				if len(st) == 0 || st[len(st)-1].c != want {
					w.WriteString("ERR ")
					w.WriteString(strconv.Itoa(i + 1))
					w.WriteString(" unexpected ")
					w.WriteByte(c)
					w.WriteByte('\n')
					done = true
				} else {
					st = st[:len(st)-1]
				}
			}
			if done {
				break
			}
		}
		if !done {
			if inStr {
				w.WriteString("ERR ")
				w.WriteString(strconv.Itoa(strCol))
				w.WriteString(" unterminated string\n")
			} else if len(st) > 0 {
				w.WriteString("ERR ")
				w.WriteString(strconv.Itoa(st[0].col))
				w.WriteString(" unclosed ")
				w.WriteByte(st[0].c)
				w.WriteByte('\n')
			} else {
				w.WriteString("OK\n")
			}
		}
		if err == io.EOF || err != nil {
			break
		}
	}
}
