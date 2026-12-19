```go
package main

import (
	"bufio"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"
)

type entry struct {
	word  string
	count int
}

func main() {
	data, _ := io.ReadAll(os.Stdin)

	var k int
	var text []byte
	idx := -1
	for i, b := range data {
		if b == '\n' {
			idx = i
			break
		}
	}
	if idx < 0 {
		k, _ = strconv.Atoi(strings.TrimSpace(string(data)))
		text = nil
	} else {
		k, _ = strconv.Atoi(strings.TrimSpace(string(data[:idx])))
		text = data[idx+1:]
	}

	counts := make(map[string]int)
	start := -1
	for i := 0; i <= len(text); i++ {
		var c byte
		isLetter := false
		if i < len(text) {
			c = text[i]
			if (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') {
				isLetter = true
			}
		}
		if isLetter {
			if start < 0 {
				start = i
			}
		} else {
			if start >= 0 {
				w := make([]byte, i-start)
				for j := start; j < i; j++ {
					b := text[j]
					if b >= 'A' && b <= 'Z' {
						b += 'a' - 'A'
					}
					w[j-start] = b
				}
				counts[string(w)]++
				start = -1
			}
		}
	}

	entries := make([]entry, 0, len(counts))
	for w, c := range counts {
		entries = append(entries, entry{w, c})
	}
	sort.Slice(entries, func(i, j int) bool {
		if entries[i].count != entries[j].count {
			return entries[i].count > entries[j].count
		}
		return entries[i].word < entries[j].word
	})

	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	n := k
	if n > len(entries) {
		n = len(entries)
	}
	if n < 0 {
		n = 0
	}
	for i := 0; i < n; i++ {
		fmt.Fprintf(out, "%s %d\n", entries[i].word, entries[i].count)
	}
}
```