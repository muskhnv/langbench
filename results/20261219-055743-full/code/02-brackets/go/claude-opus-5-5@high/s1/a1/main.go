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
