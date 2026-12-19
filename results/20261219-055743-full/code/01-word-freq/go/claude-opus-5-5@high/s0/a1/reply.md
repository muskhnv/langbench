Approach: read all of stdin at once, take K from the first line, and scan the rest byte by byte.

1. **Reading K.** Find the first newline, trim whitespace (including a possible `\r`), and parse the integer. The text is everything after that newline. If there is no newline, the text is empty.
2. **Extracting words.** Walk the text and build each maximal run of ASCII letters in a reusable buffer, lowercasing as we go. Any non-letter byte ends the current word.
3. **Counting.** Look up `m[string(buf)]` in a map. Go does not allocate for a map lookup with a converted byte slice, so a new string is created only the first time a word is seen.
4. **Ordering.** Sort the distinct words by count descending, then by word ascending in byte order. Print the first K.
5. **Output.** Use a buffered writer so printing is fast.

```go
package main

import (
	"bufio"
	"bytes"
	"io"
	"os"
	"sort"
	"strconv"
)

func main() {
	data, _ := io.ReadAll(os.Stdin)
	nl := bytes.IndexByte(data, '\n')
	var first, text []byte
	if nl < 0 {
		first = data
		text = nil
	} else {
		first = data[:nl]
		text = data[nl+1:]
	}
	k, _ := strconv.Atoi(string(bytes.TrimSpace(first)))
	m := make(map[string]int)
	buf := make([]byte, 0, 64)
	flush := func() {
		if len(buf) > 0 {
			if v, ok := m[string(buf)]; ok {
				m[string(buf)] = v + 1
			} else {
				m[string(buf)] = 1
			}
			buf = buf[:0]
		}
	}
	for _, c := range text {
		if c >= 'a' && c <= 'z' {
			buf = append(buf, c)
		} else if c >= 'A' && c <= 'Z' {
			buf = append(buf, c+32)
		} else {
			flush()
		}
	}
	flush()
	type wc struct {
		w string
		c int
	}
	arr := make([]wc, 0, len(m))
	for w, c := range m {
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