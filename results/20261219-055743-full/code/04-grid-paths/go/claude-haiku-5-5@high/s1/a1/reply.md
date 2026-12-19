This is a BFS from `S` over the grid. Each cell gets its shortest distance, and a path count that is the sum of counts from all predecessors one step closer. Counts are taken modulo 1 000 000 007. The grid has at most 10^6 cells, so flat arrays and an int32 queue keep it fast. Input rows contain no spaces, so `fmt.Fscan` can read them as tokens.

```go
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
		var row string
		fmt.Fscan(reader, &row)
		for j := 0; j < W && j < len(row); j++ {
			grid[i*W+j] = row[j]
		}
	}

	n := H * W
	start, end := -1, -1
	for i := 0; i < n; i++ {
		if grid[i] == 'S' {
			start = i
		} else if grid[i] == 'E' {
			end = i
		}
	}
	if start < 0 || end < 0 {
		fmt.Fprintln(writer, "-1 0")
		return
	}

	dist := make([]int32, n)
	for i := range dist {
		dist[i] = -1
	}
	cnt := make([]int64, n)
	queue := make([]int32, 0, n)

	dist[start] = 0
	cnt[start] = 1
	queue = append(queue, int32(start))

	dr := []int{-1, 1, 0, 0}
	dc := []int{0, 0, -1, 1}

	for head := 0; head < len(queue); head++ {
		u := int(queue[head])
		ur := u / W
		uc := u % W
		for d := 0; d < 4; d++ {
			nr := ur + dr[d]
			nc := uc + dc[d]
			if nr < 0 || nr >= H || nc < 0 || nc >= W {
				continue
			}
			v := nr*W + nc
			if grid[v] == '#' {
				continue
			}
			if dist[v] == -1 {
				dist[v] = dist[u] + 1
				cnt[v] = cnt[u]
				queue = append(queue, int32(v))
			} else if dist[v] == dist[u]+1 {
				cnt[v] = (cnt[v] + cnt[u]) % MOD
			}
		}
	}

	if dist[end] == -1 {
		fmt.Fprintln(writer, "-1 0")
		return
	}
	fmt.Fprintf(writer, "%d %d\n", dist[end], cnt[end]%MOD)
}
```