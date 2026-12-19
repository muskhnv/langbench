The program reads all of stdin, splits it into lines, and scans each line once from left to right.

**Splitting input**
- The input is split on `\n`.
- The empty piece after the final newline is dropped, so empty input produces no output.
- A trailing `\r` is stripped as a safety measure.

**Scanning outside a string**
- An opening bracket is pushed onto a stack together with its column.
- A closing bracket must match the top of the stack. If it doesn't, or the stack is empty, the program prints `ERR <col> unexpected <char>` and stops scanning that line.
- A `"` starts a string, and its column is remembered.

**Scanning inside a string**
- A `\` skips the next character, unless it is the last character of the line, in which case it escapes nothing.
- A `"` ends the string.

**End of line**
- If the scan is still inside a string, the program reports `unterminated string` at the column of the opening quote. This check comes before the unclosed-bracket check.
- Otherwise, if brackets are still open, it reports the bottom of the stack. That is the leftmost unclosed bracket.
- Otherwise it prints `OK`.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"strconv"
	"strings"
)

func check(line string) string {
	type item struct {
		c   byte
		col int
	}
	stack := make([]item, 0, 16)
	inStr := false
	strCol := 0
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
			if len(stack) == 0 || stack[len(stack)-1].c != want {
				return "ERR " + strconv.Itoa(i+1) + " unexpected " + string(c)
			}
			stack = stack[:len(stack)-1]
		}
	}
	if inStr {
		return "ERR " + strconv.Itoa(strCol) + " unterminated string"
	}
	if len(stack) > 0 {
		return "ERR " + strconv.Itoa(stack[0].col) + " unclosed " + string(stack[0].c)
	}
	return "OK"
}

func main() {
	data, _ := io.ReadAll(bufio.NewReader(os.Stdin))
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	if len(data) == 0 {
		return
	}
	s := string(data)
	lines := strings.Split(s, "\n")
	if len(lines) > 0 && lines[len(lines)-1] == "" {
		lines = lines[:len(lines)-1]
	}
	for _, l := range lines {
		l = strings.TrimSuffix(l, "\r")
		w.WriteString(check(l))
		w.WriteByte('\n')
	}
}
```