This is a BFS from `S` that also counts shortest paths. A cell's count is the sum of the counts of its neighbours one step closer, taken modulo 1 000 000 007. Because BFS pops cells in nondecreasing distance order, every predecessor's count is final before the cell is popped.

```rust
use std::io::{self, Read, Write};

fn main() {
    const MOD: u64 = 1_000_000_007;
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_ascii_whitespace();
    let h: usize = it.next().unwrap().parse().unwrap();
    let w: usize = it.next().unwrap().parse().unwrap();

    let mut grid: Vec<u8> = Vec::with_capacity(h * w);
    for _ in 0..h {
        let row = it.next().unwrap().as_bytes();
        // Assumed exactly w characters per row.
        for j in 0..w {
            grid.push(row[j]);
        }
    }

    let n = h * w;
    let mut start = 0usize;
    let mut end = 0usize;
    for idx in 0..n {
        match grid[idx] {
            b'S' => start = idx,
            b'E' => end = idx,
            _ => {}
        }
    }

    let mut dist: Vec<i64> = vec![-1; n];
    let mut cnt: Vec<u64> = vec![0; n];
    let mut queue: Vec<usize> = Vec::with_capacity(n);

    dist[start] = 0;
    cnt[start] = 1;
    queue.push(start);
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

        for t in 0..k {
            let v = neighbors[t];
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
    if dist[end] == -1 {
        writeln!(out, "-1 0").unwrap();
    } else {
        writeln!(out, "{} {}", dist[end], cnt[end] % MOD).unwrap();
    }
}
```