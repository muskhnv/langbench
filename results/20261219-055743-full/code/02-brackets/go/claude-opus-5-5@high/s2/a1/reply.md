Each line is scanned left to right with a stack of open brackets and a flag for whether we are inside a string.

**Strings**
- A `"` outside a string opens one, and we record its column.
- Inside a string, `\` skips the next character. If the backslash is the last character on the line, there is nothing to skip and the line ends inside the string.
- An unescaped `"` closes the string.
- All other characters inside a string are ignored.

**Brackets (outside strings)**
- An opening bracket is pushed together with its column.
- For a closing bracket, if the stack is empty or the top does not match, report `ERR <col> unexpected <char>` and stop scanning the line. Otherwise pop the top.

**End of line, checked in priority order**
1. If still inside a string, report the column of its opening `"`.
2. If the stack is non-empty, report its bottom element. That is the leftmost bracket still open.
3. Otherwise print `OK`.

**Input handling**
- Lines are read with a `bufio.Reader`, so lines up to 10 000 bytes need no special handling.
- A trailing `\r` is stripped if present.
- A final line without a trailing `\n` is still processed if it is non-empty.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
)

type item struct {
	ch  byte
	col int
}

func check(line string, w *bufio.Writer) {
	stack := make([]item, 0, 16)
	inStr := false
	strCol := 0
	n := len(line)
	for i := 0; i < n; i++ {
		c := line[i]
		if inStr {
			if c == '\\' {
				i++
				continue
			}
			if c == '"' {
				inStr = false
			}
			continue
		}
		switch c {
		case '"':
			inStr = true
			strCol = i + 1
		case '(', '[', '{':
			stack = append(stack, item{c, i + 1})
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
			if len(stack) == 0 || stack[len(stack)-1].ch != want {
				w.WriteString("ERR " + strconv.Itoa(i+1) + " unexpected " + string(c) + "\n")
				return
			}
			stack = stack[:len(stack)-1]
		}
	}
	if inStr {
		w.WriteString("ERR " + strconv.Itoa(strCol) + " unterminated string\n")
		return
	}
	if len(stack) > 0 {
		w.WriteString("ERR " + strconv.Itoa(stack[0].col) + " unclosed " + string(stack[0].ch) + "\n")
		return
	}
	w.WriteString("OK\n")
}

func main() {
	r := bufio.NewReaderSize(os.Stdin, 1<<20)
	w := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer w.Flush()
	for {
		s, err := r.ReadString('\n')
		if len(s) > 0 {
			hadNL := s[len(s)-1] == '\n'
			if hadNL {
				s = s[:len(s)-1]
			}
			if len(s) > 0 && s[len(s)-1] == '\r' {
				s = s[:len(s)-1]
			}
			if hadNL || len(s) > 0 {
				check(s, w)
			}
		}
		if err != nil {
			if err == io.EOF {
				break
			}
			break
		}
	}
}
```