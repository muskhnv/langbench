```go
package main

import (
	"bufio"
	"fmt"
	"os"
)

func checkLine(line string) string {
	type open struct {
		ch  byte
		col int
	}
	var stack []open
	inString := false
	strStart := 0
	n := len(line)
	i := 0
	for i < n {
		c := line[i]
		col := i + 1
		if inString {
			if c == '\\' {
				// escapes the next character if there is one
				if i+1 < n {
					i += 2
					continue
				}
				i++
				continue
			}
			if c == '"' {
				inString = false
			}
			i++
			continue
		}
		switch c {
		case '"':
			inString = true
			strStart = col
		case '(', '[', '{':
			stack = append(stack, open{c, col})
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
				return fmt.Sprintf("ERR %d unexpected %c", col, c)
			}
			stack = stack[:len(stack)-1]
		}
		i++
	}
	if inString {
		return fmt.Sprintf("ERR %d unterminated string", strStart)
	}
	if len(stack) > 0 {
		return fmt.Sprintf("ERR %d unclosed %c", stack[0].col, stack[0].ch)
	}
	return "OK"
}

func main() {
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 1<<20), 1<<24)
	w := bufio.NewWriter(os.Stdout)
	defer w.Flush()
	for scanner.Scan() {
		line := scanner.Text()
		fmt.Fprintln(w, checkLine(line))
	}
}
```