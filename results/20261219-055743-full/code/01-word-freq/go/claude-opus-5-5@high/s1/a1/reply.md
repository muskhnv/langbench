Approach:

- Read all of stdin at once.
- Take the first line as `K`, trimming spaces and any `\r`.
- Scan the remaining bytes. Each maximal run of ASCII letters is lowercased and counted in a map.
- Sort the distinct words by count descending, then by word ascending.
- Print the first `K` entries through a buffered writer.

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
	idx := strings.IndexByte(string(data), '\n')
	var first string
	var rest []byte
	if idx < 0 {
		first = string(data)
		rest = nil
	} else {
		first = string(data[:idx])
		rest = data[idx+1:]
	}
	k, _ := strconv.Atoi(strings.TrimSpace(first))
	counts := make(map[string]int)
	buf := make([]byte, 0, 64)
	for i := 0; i <= len(rest); i++ {
		var c byte
		isL := false
		if i < len(rest) {
			c = rest[i]
			if c >= 'A' && c <= 'Z' {
				c += 32
				isL = true
			} else if c >= 'a' && c <= 'z' {
				isL = true
			}
		}
		if isL {
			buf = append(buf, c)
		} else if len(buf) > 0 {
			counts[string(buf)]++
			buf = buf[:0]
		}
	}
	type wc struct {
		w string
		c int
	}
	arr := make([]wc, 0, len(counts))
	for w, c := range counts {
		arr = append(arr, wc{w, c})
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