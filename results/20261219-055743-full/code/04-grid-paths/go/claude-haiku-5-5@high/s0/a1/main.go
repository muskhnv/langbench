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
	grid := make([]byte, H*W)
	for i := 0; i < H; i++ {
		var s string
		fmt.Fscan(reader, &s)
		copy(grid[i*W:(i+1)*W], s[:W])
	}

	sIdx, eIdx := -1, -1
	for i := 0; i < H*W; i++ {
		if grid[i] == 'S' {
			sIdx = i
		} else if grid[i] == 'E' {
			eIdx = i
		}
	}

	N := H * W
	dist := make([]int32, N)
	for i := range dist {
		dist[i] = -1
	}
	cnt := make([]int64, N)
	queue := make([]int32, 0, N)

	if sIdx < 0 || eIdx < 0 {
		fmt.Fprintln(writer, "-1 0")
		return
	}

	dist[sIdx] = 0
	cnt[sIdx] = 1
	queue = append(queue, int32(sIdx))

	for head := 0; head < len(queue); head++ {
		u := int(queue[head])
		r := u / W
		c := u % W
		du := dist[u]
		cu := cnt[u]

		try := func(v int) {
			if grid[v] == '#' {
				return
			}
			if dist[v] == -1 {
				dist[v] = du + 1
				cnt[v] = cu
				queue = append(queue, int32(v))
			} else if dist[v] == du+1 {
				cnt[v] = (cnt[v] + cu) % MOD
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

	if dist[eIdx] == -1 {
		fmt.Fprintln(writer, "-1 0")
		return
	}
	fmt.Fprintf(writer, "%d %d\n", dist[eIdx], cnt[eIdx]%MOD)
}
