```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"strings"
)

type item struct {
	c   byte
	col int
}

func match(open byte) byte {
	switch open {
	case '(':
		return ')'
	case '[':
		return ']'
	case '{':
		return '}'
	}
	return 0
}

func check(line string) string {
	var stack []item
	inStr := false
	strCol := 0
	for i := 0; i < len(line); i++ {
		c := line[i]
		col := i + 1
		if inStr {
			if c == '\\' {
				i++ // skip escaped character (may run past end: unterminated)
			} else if c == '"' {
				inStr = false
			}
			continue
		}
		switch c {
		case '"':
			inStr = true
			strCol = col
		case '(', '[', '{':
			stack = append(stack, item{c, col})
		case ')', ']', '}':
			if len(stack) == 0 || match(stack[len(stack)-1].c) != c {
				return fmt.Sprintf("ERR %d unexpected %c", col, c)
			}
			stack = stack[:len(stack)-1]
		}
	}
	if inStr {
		return fmt.Sprintf("ERR %d unterminated string", strCol)
	}
	if len(stack) > 0 {
		return fmt.Sprintf("ERR %d unclosed %c", stack[0].col, stack[0].c)
	}
	return "OK"
}

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<16)
	writer := bufio.NewWriter(os.Stdout)
	defer writer.Flush()

	for {
		line, err := reader.ReadString('\n')
		if err != nil && err != io.EOF {
			break
		}
		if err == io.EOF && len(line) == 0 {
			break
		}
		line = strings.TrimSuffix(line, "\n")
		line = strings.TrimSuffix(line, "\r")
		fmt.Fprintln(writer, check(line))
		if err == io.EOF {
			break
		}
	}
}
```