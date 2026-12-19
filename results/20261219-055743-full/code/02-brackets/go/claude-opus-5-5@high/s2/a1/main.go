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
