```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strings"
)

type openBr struct {
	ch  byte
	col int
}

func matchOf(c byte) byte {
	switch c {
	case ')':
		return '('
	case ']':
		return '['
	case '}':
		return '{'
	}
	return 0
}

func checkLine(line string) string {
	var stack []openBr
	inString := false
	strStart := 0
	n := len(line)
	for i := 0; i < n; i++ {
		c := line[i]
		col := i + 1
		if inString {
			if c == '\\' {
				if i+1 < n {
					i++
				} else {
					// backslash at end escapes nothing; string remains unterminated
				}
				continue
			}
			if c == '"' {
				inString = false
			}
			continue
		}
		switch c {
		case '"':
			inString = true
			strStart = col
		case '(', '[', '{':
			stack = append(stack, openBr{c, col})
		case ')', ']', '}':
			if len(stack) == 0 || stack[len(stack)-1].ch != matchOf(c) {
				return fmt.Sprintf("ERR %d unexpected %c", col, c)
			}
			stack = stack[:len(stack)-1]
		}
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
	reader := bufio.NewReaderSize(os.Stdin, 1<<16)
	writer := bufio.NewWriter(os.Stdout)
	defer writer.Flush()
	for {
		line, err := reader.ReadString('\n')
		if err == io.EOF && len(line) == 0 {
			break
		}
		line = strings.TrimSuffix(line, "\n")
		writer.WriteString(checkLine(line))
		writer.WriteString("\n")
		if err != nil {
			break
		}
	}
}
```