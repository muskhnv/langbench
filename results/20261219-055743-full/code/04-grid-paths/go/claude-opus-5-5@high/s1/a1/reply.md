The program runs a breadth-first search from `S` and counts shortest paths during the search.

1. **Distances.** BFS on a grid with unit-cost moves reaches cells in non-decreasing order of distance. So the first time a cell is discovered, its distance is final: `dist[u] + 1`, where `u` is the cell being expanded.
2. **Counting.** A shortest path to cell `v` must arrive from some neighbour `u` with `dist[u] = dist[v] - 1`.
   - When `v` is first discovered from `u`, set `cnt[v] = cnt[u]`.
   - Each later time `v` is reached from another `u` with `dist[v] == dist[u] + 1`, add `cnt[u]` to `cnt[v]`, modulo 1 000 000 007.
   - BFS processes every cell at distance `d` before any cell at distance `d + 1`. So `cnt[u]` is already final when `u` is dequeued, and every contribution to `cnt[v]` arrives before `v` is expanded.
3. **Answer.** If `E` was never reached, print `-1 0`; otherwise print `dist[E]` and `cnt[E]`.

For the example, the top route reaches `(1,2)` and then has two ways to finish. The left route has one way. That gives `5 3`.

Input is read with a word-splitting scanner, which also discards any trailing `\r`. Each of the H·W ≤ 10⁶ cells is processed once, so the run time is linear in the grid size.

```go
package main

import (
	"bufio"
	"fmt"
	"os"
	"strconv"
)

func main() {
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 1<<20), 1<<22)
	sc.Split(bufio.ScanWords)
	sc.Scan()
	H, _ := strconv.Atoi(sc.Text())
	sc.Scan()
	W, _ := strconv.Atoi(sc.Text())
	grid := make([]byte, H*W)
	s, e := -1, -1
	for i := 0; i < H; i++ {
		sc.Scan()
		row := sc.Bytes()
		for j := 0; j < W && j < len(row); j++ {
			c := row[j]
			grid[i*W+j] = c
			if c == 'S' {
				s = i*W + j
			} else if c == 'E' {
				e = i*W + j
			}
		}
	}
	const MOD = 1000000007
	n := H * W
	dist := make([]int32, n)
	for i := range dist {
		dist[i] = -1
	}
	cnt := make([]int64, n)
	q := make([]int32, 0, n)
	dist[s] = 0
	cnt[s] = 1
	q = append(q, int32(s))
	for h := 0; h < len(q); h++ {
		u := int(q[h])
		r, c := u/W, u%W
		du := dist[u]
		try := func(v int) {
			if grid[v] == '#' {
				return
			}
			if dist[v] == -1 {
				dist[v] = du + 1
				cnt[v] = cnt[u]
				q = append(q, int32(v))
			} else if dist[v] == du+1 {
				cnt[v] = (cnt[v] + cnt[u]) % MOD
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
	if e < 0 || dist[e] == -1 {
		fmt.Println("-1 0")
		return
	}
	fmt.Println(dist[e], cnt[e]%MOD)
}
```