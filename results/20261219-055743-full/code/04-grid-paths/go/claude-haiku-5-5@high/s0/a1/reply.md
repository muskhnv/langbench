## Approach

This is a breadth-first search from `S` that also counts shortest paths.

- **Distances and counts:** `dist[v]` is the BFS distance from `S`, and `cnt[v]` is the number of shortest paths to `v` modulo 1 000 000 007. Start with `cnt[S] = 1`.
- **Transitions:** when expanding `u` to a free neighbour `v`:
  - If `v` is unvisited, set `dist[v] = dist[u] + 1`, set `cnt[v] = cnt[u]`, and enqueue it.
  - Otherwise, if `dist[v] == dist[u] + 1`, `v` lies on another shortest path, so add `cnt[u]` to `cnt[v]`.
- **Correctness of the counts:** BFS pops cells in non-decreasing distance order. Every predecessor of `v` (a cell at distance `dist[v] - 1`) is popped before `v` is, so `cnt[v]` is final by the time `v` is expanded.
- **Output:** if `E` is unvisited, print `-1 0`. Otherwise print `dist[E] cnt[E]`.

The grid has at most 10^6 cells, so flat slices indexed by `r*W + c` and an `int32` queue keep this fast and memory-light.

## Solution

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
```