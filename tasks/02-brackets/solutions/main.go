package main

import (
	"bufio"
	"bytes"
	"io"
	"os"
	"strconv"
)

type open struct {
	ch  byte
	col int
}

// check writes the verdict for one line (without the trailing newline) to out.
func check(line []byte, stack []open, out *bufio.Writer) []open {
	stack = stack[:0]
	inStr, esc := false, false
	strCol := 0
	for i, ch := range line {
		col := i + 1
		if inStr {
			switch {
			case esc:
				esc = false
			case ch == '\\':
				esc = true
			case ch == '"':
				inStr = false
			}
			continue
		}
		switch ch {
		case '"':
			inStr, strCol = true, col
		case '(', '[', '{':
			stack = append(stack, open{ch, col})
		case ')', ']', '}':
			want := byte('(')
			if ch == ']' {
				want = '['
			} else if ch == '}' {
				want = '{'
			}
			if len(stack) == 0 || stack[len(stack)-1].ch != want {
				out.WriteString("ERR ")
				out.WriteString(strconv.Itoa(col))
				out.WriteString(" unexpected ")
				out.WriteByte(ch)
				out.WriteByte('\n')
				return stack
			}
			stack = stack[:len(stack)-1]
		}
	}
	switch {
	case inStr:
		out.WriteString("ERR ")
		out.WriteString(strconv.Itoa(strCol))
		out.WriteString(" unterminated string\n")
	case len(stack) > 0:
		out.WriteString("ERR ")
		out.WriteString(strconv.Itoa(stack[0].col))
		out.WriteString(" unclosed ")
		out.WriteByte(stack[0].ch)
		out.WriteByte('\n')
	default:
		out.WriteString("OK\n")
	}
	return stack
}

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	out := bufio.NewWriterSize(os.Stdout, 1<<16)
	defer out.Flush()
	if len(data) == 0 {
		return // no lines at all
	}
	data = bytes.TrimSuffix(data, []byte{'\n'}) // "\n" alone is one empty line
	var stack []open
	for line := range bytes.SplitSeq(data, []byte{'\n'}) {
		stack = check(line, stack, out)
	}
}
