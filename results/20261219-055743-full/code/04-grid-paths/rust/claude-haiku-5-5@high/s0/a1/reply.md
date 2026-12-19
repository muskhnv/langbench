This is a BFS from `S` over the free cells. Each cell's path count is the sum of the counts of its predecessors one step closer to `S`, taken modulo 1 000 000 007. Cells are processed in distance order, so a cell's count is final by the time it is popped. The answer is the distance and count at `E`, or `-1 0` if `E` is never reached.

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_whitespace();
    let h: usize = it.next().unwrap().parse().unwrap();
    let w: usize = it.next().unwrap().parse().unwrap();
    const MOD: u64 = 1_000_000_007;

    let mut grid: Vec<u8> = Vec::with_capacity(h * w);
    for _ in 0..h {
        let row = it.next().unwrap().as_bytes();
        for j in 0..w {
            grid.push(row[j]);
        }
    }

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
        let du = dist[u];
        let cu = cnt[u];

        let mut neighbors: [usize; 4] = [usize::MAX; 4];
        let mut k = 0;
        if r > 0 {
            neighbors[k] = u - w;
            k += 1;
        }
        if r + 1 < h {
            neighbors[k] = u + w;
            k += 1;
        }
        if c > 0 {
            neighbors[k] = u - 1;
            k += 1;
        }
        if c + 1 < w {
            neighbors[k] = u + 1;
            k += 1;
        }

        for idx in 0..k {
            let v = neighbors[idx];
            if grid[v] == b'#' {
                continue;
            }
            if dist[v] == -1 {
                dist[v] = du + 1;
                cnt[v] = cu;
                queue.push(v);
            } else if dist[v] == du + 1 {
                cnt[v] = (cnt[v] + cu) % MOD;
            }
        }
    }

    let stdout = io::stdout();
    let mut out = stdout.lock();
    if dist[e] == -1 {
        writeln!(out, "-1 0").unwrap();
    } else {
        writeln!(out, "{} {}", dist[e], cnt[e] % MOD).unwrap();
    }
}
```