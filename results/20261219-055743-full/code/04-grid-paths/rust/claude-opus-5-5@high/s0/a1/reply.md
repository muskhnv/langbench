Approach: run a BFS from `S`, tracking for each cell its distance and the number of shortest paths that reach it.

- Start with `dist[S] = 0` and `cnt[S] = 1`.
- When popping cell `u`, look at each free, in-grid neighbor `v`:
  - If `v` is unvisited, set `dist[v] = dist[u] + 1`, set `cnt[v] = cnt[u]`, and push `v`.
  - If `dist[v] == dist[u] + 1`, add `cnt[u]` to `cnt[v]` modulo 1 000 000 007.
- BFS pops cells in nondecreasing distance order. So by the time `u` is popped, every predecessor at distance `dist[u] - 1` has already been processed, and `cnt[u]` is final.
- If `E` is never reached, print `-1 0`; otherwise print `dist[E] cnt[E]`.

Input handling: lines are read by splitting on whitespace. The grid contains no spaces, so each of the next `H` tokens is one row. The program uses flat arrays of size `H·W` and a `Vec` used as a queue. With at most 10^6 cells, this runs in linear time.

```rust
use std::io::*;

fn main() {
    let mut s = String::new();
    stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let h: usize = it.next().unwrap().parse().unwrap();
    let w: usize = it.next().unwrap().parse().unwrap();
    let mut g = vec![b'#'; h * w];
    let mut st = 0usize;
    let mut en = 0usize;
    for i in 0..h {
        let row = it.next().unwrap_or("").as_bytes();
        for j in 0..w.min(row.len()) {
            let c = row[j];
            g[i * w + j] = c;
            if c == b'S' {
                st = i * w + j;
            }
            if c == b'E' {
                en = i * w + j;
            }
        }
    }
    const M: u64 = 1_000_000_007;
    let mut dist = vec![-1i32; h * w];
    let mut cnt = vec![0u64; h * w];
    let mut q: Vec<usize> = Vec::with_capacity(h * w);
    dist[st] = 0;
    cnt[st] = 1;
    q.push(st);
    let mut head = 0;
    while head < q.len() {
        let u = q[head];
        head += 1;
        let r = u / w;
        let c = u % w;
        let du = dist[u];
        let cu = cnt[u];
        let mut nb = [usize::MAX; 4];
        if r > 0 {
            nb[0] = u - w;
        }
        if r + 1 < h {
            nb[1] = u + w;
        }
        if c > 0 {
            nb[2] = u - 1;
        }
        if c + 1 < w {
            nb[3] = u + 1;
        }
        for &v in nb.iter() {
            if v == usize::MAX || g[v] == b'#' {
                continue;
            }
            if dist[v] == -1 {
                dist[v] = du + 1;
                cnt[v] = cu;
                q.push(v);
            } else if dist[v] == du + 1 {
                cnt[v] = (cnt[v] + cu) % M;
            }
        }
    }
    if dist[en] == -1 {
        println!("-1 0");
    } else {
        println!("{} {}", dist[en], cnt[en] % M);
    }
}
```