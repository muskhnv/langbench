The approach is a breadth-first search from `S` that also counts shortest paths.

- BFS visits cells in order of distance from `S`.
- When a cell `u` is popped, look at each free neighbour `v`:
  - If `v` is unvisited, set `dist[v] = dist[u] + 1`, set `cnt[v] = cnt[u]`, and push `v`.
  - Otherwise, if `dist[v] == dist[u] + 1`, add `cnt[u]` to `cnt[v]`.
- `cnt[u]` is final by the time `u` is popped. Every predecessor of `u` sits at distance `dist[u] - 1`, and all such cells leave the queue before `u` does.
- Counts are kept modulo 1 000 000 007.
- If `E` is never reached, print `-1 0`.

Implementation notes:

- Read input with a large buffered reader and parse tokens with `Fscan`.
- Each row is read as a whitespace-free string token, which is safe because rows contain only `.`, `#`, `S` and `E`.
- The grid has up to 10^6 cells, so `dist` is an `int32` array and the queue is a flat slice of cell indices.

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
	if s < 0 || e < 0 {
		fmt.Println("-1 0")
		return
	}
	n := h * w
	dist := make([]int32, n)
	for i := range dist {
		dist[i] = -1
	}
	cnt := make([]int64, n)
	q := make([]int32, 0, n)
	dist[s] = 0
	cnt[s] = 1
	q = append(q, int32(s))
	for head := 0; head < len(q); head++ {
		u := int(q[head])
		r, c := u/w, u%w
		du := dist[u]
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
				cnt[v] = cnt[u]
				q = append(q, int32(v))
			} else if dist[v] == du+1 {
				cnt[v] = (cnt[v] + cnt[u]) % MOD
			}
		}
	}
	if dist[e] < 0 {
		fmt.Println("-1 0")
		return
	}
	fmt.Println(dist[e], cnt[e]%MOD)
}
```