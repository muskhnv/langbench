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
