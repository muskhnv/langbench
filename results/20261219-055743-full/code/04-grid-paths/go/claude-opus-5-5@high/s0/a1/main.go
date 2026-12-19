package main

import (
	"bufio"
	"fmt"
	"os"
)

const MOD = 1000000007

func main() {
	reader := bufio.NewReaderSize(os.Stdin, 1<<20)
	writer := bufio.NewWriter(os.Stdout)
	defer writer.Flush()

	var h, w int
	fmt.Fscan(reader, &h, &w)
	grid := make([]byte, h*w)
	s, e := -1, -1
	for i := 0; i < h; i++ {
		var line string
		fmt.Fscan(reader, &line)
		for j := 0; j < w && j < len(line); j++ {
			c := line[j]
			grid[i*w+j] = c
			if c == 'S' {
				s = i*w + j
			} else if c == 'E' {
				e = i*w + j
			}
		}
	}
	n := h * w
	dist := make([]int32, n)
	for i := range dist {
		dist[i] = -1
	}
	cnt := make([]int64, n)
	if s < 0 || e < 0 {
		fmt.Fprintln(writer, "-1 0")
		return
	}
	queue := make([]int32, 0, n)
	dist[s] = 0
	cnt[s] = 1
	queue = append(queue, int32(s))
	for head := 0; head < len(queue); head++ {
		u := int(queue[head])
		r, c := u/w, u%w
		du := dist[u]
		cu := cnt[u]
		var nb [4]int
		k := 0
		if r > 0 {
			nb[k] = u - w
			k++
		}
		if r < h-1 {
			nb[k] = u + w
			k++
		}
		if c > 0 {
			nb[k] = u - 1
			k++
		}
		if c < w-1 {
			nb[k] = u + 1
			k++
		}
		for t := 0; t < k; t++ {
			v := nb[t]
			if grid[v] == '#' || grid[v] == 0 {
				continue
			}
			if dist[v] == -1 {
				dist[v] = du + 1
				cnt[v] = cu
				queue = append(queue, int32(v))
			} else if dist[v] == du+1 {
				cnt[v] = (cnt[v] + cu) % MOD
			}
		}
	}
	if dist[e] == -1 {
		fmt.Fprintln(writer, "-1 0")
	} else {
		fmt.Fprintln(writer, dist[e], cnt[e]%MOD)
	}
}
