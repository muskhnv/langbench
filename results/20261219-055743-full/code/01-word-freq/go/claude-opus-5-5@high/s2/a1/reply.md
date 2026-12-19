Approach:

1. **Read input.** Read all of stdin at once. Find the first newline; the text before it holds `K` (trimmed of whitespace and `\r`). Everything after it is the text. If there is no newline, the text is empty.
2. **Count words.** Scan the text byte by byte, collecting runs of ASCII letters. Lowercase each letter by OR-ing it with `0x20`. When a run ends, increment that word's count in a map.
3. **Sort and print.** Sort the entries by count descending, then by word ascending (byte order), and print up to `K` of them through a buffered writer.

```go
package main

import (
	"bufio"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
)

func main() {
	data, _ := io.ReadAll(os.Stdin)
	nl := -1
	for i, c := range data {
		if c == '\n' {
			nl = i
			break
		}
	}
	var first []byte
	var text []byte
	if nl < 0 {
		first = data
	} else {
		first = data[:nl]
		text = data[nl+1:]
	}
	k, _ := strconv.Atoi(strings.TrimSpace(string(first)))
	counts := make(map[string]int)
	buf := make([]byte, 0, 64)
	for _, c := range text {
		if (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') {
			buf = append(buf, c|0x20)
		} else if len(buf) > 0 {
			counts[string(buf)]++
			buf = buf[:0]
		}
	}
	if len(buf) > 0 {
		counts[string(buf)]++
	}
	type kv struct {
		w string
		c int
	}
	arr := make([]kv, 0, len(counts))
	for w, c := range counts {
		arr = append(arr, kv{w, c})
	}
	sort.Slice(arr, func(i, j int) bool {
		if arr[i].c != arr[j].c {
			return arr[i].c > arr[j].c
		}
		return arr[i].w < arr[j].w
	})
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for i := 0; i < len(arr) && i < k; i++ {
		out.WriteString(arr[i].w)
		out.WriteByte(' ')
		out.WriteString(strconv.Itoa(arr[i].c))
		out.WriteByte('\n')
	}
}
```