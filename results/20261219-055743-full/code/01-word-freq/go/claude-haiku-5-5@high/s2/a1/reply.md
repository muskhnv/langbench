This reads all of stdin, takes `K` from the first line, and splits the rest into maximal runs of ASCII letters, lowercased. It counts them in a map, sorts by count descending then word ascending, and prints the top `K`.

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
	s := string(data)

	var firstLine string
	var rest string
	idx := strings.IndexByte(s, '\n')
	if idx < 0 {
		firstLine = s
		rest = ""
	} else {
		firstLine = s[:idx]
		rest = s[idx+1:]
	}
	k, err := strconv.Atoi(strings.TrimSpace(firstLine))
	if err != nil {
		k = 0
	}

	counts := make(map[string]int)
	n := len(rest)
	i := 0
	buf := make([]byte, 0, 64)
	for i < n {
		c := rest[i]
		if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') {
			buf = buf[:0]
			for i < n {
				c = rest[i]
				if c >= 'A' && c <= 'Z' {
					buf = append(buf, c+('a'-'A'))
				} else if c >= 'a' && c <= 'z' {
					buf = append(buf, c)
				} else {
					break
				}
				i++
			}
			counts[string(buf)]++
		} else {
			i++
		}
	}

	type entry struct {
		word  string
		count int
	}
	entries := make([]entry, 0, len(counts))
	for w, c := range counts {
		entries = append(entries, entry{w, c})
	}
	sort.Slice(entries, func(a, b int) bool {
		if entries[a].count != entries[b].count {
			return entries[a].count > entries[b].count
		}
		return entries[a].word < entries[b].word
	})

	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for j := 0; j < len(entries) && j < k; j++ {
		out.WriteString(entries[j].word)
		out.WriteByte(' ')
		out.WriteString(strconv.Itoa(entries[j].count))
		out.WriteByte('\n')
	}
}
```