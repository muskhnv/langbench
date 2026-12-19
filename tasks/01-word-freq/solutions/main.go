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
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	first, rest, _ := bytes.Cut(data, []byte{'\n'})
	k, err := strconv.Atoi(string(bytes.TrimSpace(first)))
	if err != nil {
		panic(err)
	}

	counts := make(map[string]int)
	word := make([]byte, 0, 64)
	for i := 0; i <= len(rest); i++ {
		if i < len(rest) {
			c := rest[i]
			if c >= 'A' && c <= 'Z' {
				word = append(word, c+('a'-'A'))
				continue
			}
			if c >= 'a' && c <= 'z' {
				word = append(word, c)
				continue
			}
		}
		if len(word) > 0 {
			counts[string(word)]++ // no allocation when the key already exists
			word = word[:0]
		}
	}

	type entry struct {
		w string
		n int
	}
	entries := make([]entry, 0, len(counts))
	for w, n := range counts {
		entries = append(entries, entry{w, n})
	}
	sort.Slice(entries, func(i, j int) bool {
		if entries[i].n != entries[j].n {
			return entries[i].n > entries[j].n
		}
		return entries[i].w < entries[j].w
	})
	if len(entries) > k {
		entries = entries[:k]
	}

	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for _, e := range entries {
		out.WriteString(e.w)
		out.WriteByte(' ')
		out.WriteString(strconv.Itoa(e.n))
		out.WriteByte('\n')
	}
}
