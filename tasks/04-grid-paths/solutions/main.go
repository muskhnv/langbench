package main

import (
	"bufio"
	"bytes"
	"fmt"
	"io"
	"os"
)

const mod = 1_000_000_007

func main() {
	data, err := io.ReadAll(bufio.NewReader(os.Stdin))
	if err != nil {
		panic(err)
	}
	header, rest, _ := bytes.Cut(data, []byte{'\n'})
	var h, w int
	if _, err := fmt.Sscan(string(header), &h, &w); err != nil {
		panic(err)
	}

	grid := make([]byte, 0, h*w)
	for r := 0; r < h; r++ {
		var row []byte
		row, rest, _ = bytes.Cut(rest, []byte{'\n'})
		grid = append(grid, row[:w]...)
	}
	s := bytes.IndexByte(grid, 'S')
	e := bytes.IndexByte(grid, 'E')

	n := h * w
	dist := make([]int32, n)
	for i := range dist {
		dist[i] = -1
	}
	ways := make([]int32, n)
	queue := make([]int32, 0, n)
	dist[s], ways[s] = 0, 1
	queue = append(queue, int32(s))

	for head := 0; head < len(queue); head++ {
		v := int(queue[head])
		r, c := v/w, v%w
		relax := func(u int) {
			if grid[u] == '#' {
				return
			}
			switch dist[u] {
			case -1:
				dist[u] = dist[v] + 1
				ways[u] = ways[v]
				queue = append(queue, int32(u))
			case dist[v] + 1:
				ways[u] = int32((int64(ways[u]) + int64(ways[v])) % mod)
			}
		}
		if r > 0 {
			relax(v - w)
		}
		if r+1 < h {
			relax(v + w)
		}
		if c > 0 {
			relax(v - 1)
		}
		if c+1 < w {
			relax(v + 1)
		}
	}

	if dist[e] < 0 {
		fmt.Println("-1 0")
		return
	}
	fmt.Println(dist[e], ways[e])
}
