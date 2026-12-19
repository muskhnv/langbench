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

	var H, W int
	fmt.Fscan(reader, &H, &W)
	n := H * W
	free := make([]bool, n)
	s, e := -1, -1
	for i := 0; i < H; i++ {
		var row string
		fmt.Fscan(reader, &row)
		for j := 0; j < W; j++ {
			var ch byte = '#'
			if j < len(row) {
				ch = row[j]
			}
			idx := i*W + j
			switch ch {
			case '#':
				free[idx] = false
			case 'S':
				free[idx] = true
				s = idx
			case 'E':
				free[idx] = true
				e = idx
			default:
				free[idx] = true
			}
		}
	}

	if s < 0 || e < 0 {
		fmt.Fprintln(writer, "-1 0")
		return
	}

	dist := make([]int32, n)
	for i := range dist {
		dist[i] = -1
	}
	cnt := make([]uint32, n)
	queue := make([]int32, 0, n)

	dist[s] = 0
	cnt[s] = 1
	queue = append(queue, int32(s))

	for head := 0; head < len(queue); head++ {
		u := int(queue[head])
		r := u / W
		c := u % W
		du := dist[u]
		cu := cnt[u]

		try := func(v int) {
			if !free[v] {
				return
			}
			if dist[v] == -1 {
				dist[v] = du + 1
				cnt[v] = cu
				queue = append(queue, int32(v))
			} else if dist[v] == du+1 {
				cnt[v] = uint32((uint64(cnt[v]) + uint64(cu)) % MOD)
			}
		}

		if r > 0 {
			try(u - W)
		}
		if r < H-1 {
			try(u + W)
		}
		if c > 0 {
			try(u - 1)
		}
		if c < W-1 {
			try(u + 1)
		}
	}

	if dist[e] < 0 {
		fmt.Fprintln(writer, "-1 0")
		return
	}
	fmt.Fprintf(writer, "%d %d\n", dist[e], cnt[e])
}
