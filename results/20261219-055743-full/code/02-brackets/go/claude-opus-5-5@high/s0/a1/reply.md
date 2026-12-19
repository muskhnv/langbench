The program scans each line once, byte by byte, using a stack of open brackets and a flag for whether it is inside a string.

- **Columns:** a column is the byte index plus 1.
- **Stack entries:** each entry stores the bracket character and its column.
- **Outside a string:**
  - An opening bracket is pushed onto the stack.
  - A closing bracket must match the top of the stack. If it doesn't, or the stack is empty, the program reports `unexpected` and stops scanning that line.
  - A `"` starts a string, and its column is remembered.
- **Inside a string:**
  - A backslash skips the next character, but only if one exists. A trailing backslash therefore leaves the string unterminated.
  - A `"` ends the string.
  - Brackets are ignored.
- **End of line:** if the line ended inside a string, the program reports `unterminated string` at the opening quote's column. Otherwise, if the stack is non-empty, the leftmost open bracket is the bottom of the stack (`st[0]`). If neither applies, the line is `OK`.
- **Input handling:**
  - A trailing `\r` is removed, which is safe because input is printable ASCII.
  - A final line without `\n` is still processed if it is non-empty.

```go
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
```