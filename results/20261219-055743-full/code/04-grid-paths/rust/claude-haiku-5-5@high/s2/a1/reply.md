This is a BFS from `S` that also counts shortest paths. Cells are processed in order of distance, so when a cell is popped its path count is final. Each neighbour one step further away adds this cell's count to its own, modulo 1 000 000 007. The grid has at most 10^6 cells, so the BFS runs in O(H·W).

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_whitespace();
    let h: usize = it.next().unwrap().parse().unwrap();
    let w: usize = it.next().unwrap().parse().unwrap();
    let mut grid: Vec<u8> = Vec::with_capacity(h * w);
    for _ in 0..h {
        let line = it.next().unwrap().as_bytes();
        for j in 0..w {
            grid.push(line[j]);
        }
    }

    const MOD: u64 = 1_000_000_007;
    let n = h * w;
    let mut s = 0usize;
    let mut e = 0usize;
    for i in 0..n {
        if grid[i] == b'S' {
            s = i;
        } else if grid[i] == b'E' {
            e = i;
        }
    }

    let mut dist: Vec<i64> = vec![-1; n];
    let mut cnt: Vec<u64> = vec![0; n];
    let mut queue: Vec<usize> = Vec::with_capacity(n);
    dist[s] = 0;
    cnt[s] = 1;
    queue.push(s);
    let mut head = 0usize;
    while head < queue.len() {
        let u = queue[head];
        head += 1;
        let r = u / w;
        let c = u % w;
        let mut nbrs: [usize; 4] = [usize::MAX; 4];
        let mut k = 0;
        if r > 0 {
            nbrs[k] = u - w;
            k += 1;
        }
        if r + 1 < h {
            nbrs[k] = u + w;
            k += 1;
        }
        if c > 0 {
            nbrs[k] = u - 1;
            k += 1;
        }
        if c + 1 < w {
            nbrs[k] = u + 1;
            k += 1;
        }
        for idx in 0..k {
            let v = nbrs[idx];
            if grid[v] == b'#' {
                continue;
            }
            if dist[v] == -1 {
                dist[v] = dist[u] + 1;
                cnt[v] = cnt[u];
                queue.push(v);
            } else if dist[v] == dist[u] + 1 {
                cnt[v] = (cnt[v] + cnt[u]) % MOD;
            }
        }
    }

    let out = io::stdout();
    let mut out = out.lock();
    if dist[e] == -1 {
        writeln!(out, "-1 0").unwrap();
    } else {
        writeln!(out, "{} {}", dist[e], cnt[e] % MOD).unwrap();
    }
}
```