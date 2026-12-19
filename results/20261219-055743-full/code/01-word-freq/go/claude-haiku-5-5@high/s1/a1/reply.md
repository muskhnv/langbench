This program reads all of stdin, takes the first line as `K`, and scans the rest byte by byte. Each maximal run of ASCII letters is lowercased and counted in a map. The words are then sorted by count descending, then alphabetically, and the first `K` are printed through a buffered writer.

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
	s := string(data)

	var firstLine, text string
	if idx := strings.IndexByte(s, '\n'); idx >= 0 {
		firstLine = s[:idx]
		text = s[idx+1:]
	} else {
		firstLine = s
		text = ""
	}

	k, err := strconv.Atoi(strings.TrimSpace(firstLine))
	if err != nil {
		k = 0
	}

	counts := make(map[string]int)
	buf := make([]byte, 0, 64)
	flush := func() {
		if len(buf) > 0 {
			counts[string(buf)]++
			buf = buf[:0]
		}
	}
	for i := 0; i < len(text); i++ {
		c := text[i]
		if c >= 'A' && c <= 'Z' {
			buf = append(buf, c+('a'-'A'))
		} else if c >= 'a' && c <= 'z' {
			buf = append(buf, c)
		} else {
			flush()
		}
	}
	flush()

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
	for i := 0; i < len(entries) && i < k; i++ {
		fmt.Fprintf(out, "%s %d\n", entries[i].word, entries[i].count)
	}
}
```