use std::io::*;
use std::collections::VecDeque;

fn main() {
    let mut s = String::new();
    stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let h: usize = it.next().unwrap().parse().unwrap();
    let w: usize = it.next().unwrap().parse().unwrap();
    let mut g = vec![0u8; h * w];
    let mut st = 0;
    let mut en = 0;
    for i in 0..h {
        let row = it.next().unwrap_or("").as_bytes();
        for j in 0..w {
            let c = if j < row.len() { row[j] } else { b'#' };
            g[i * w + j] = c;
            if c == b'S' { st = i * w + j; }
            if c == b'E' { en = i * w + j; }
        }
    }
    const M: u64 = 1_000_000_007;
    let mut dist = vec![-1i64; h * w];
    let mut cnt = vec![0u64; h * w];
    dist[st] = 0;
    cnt[st] = 1;
    let mut q = VecDeque::new();
    q.push_back(st);
    while let Some(u) = q.pop_front() {
        let (r, c) = (u / w, u % w);
        let mut nb = [usize::MAX; 4];
        if r > 0 { nb[0] = u - w; }
        if r + 1 < h { nb[1] = u + w; }
        if c > 0 { nb[2] = u - 1; }
        if c + 1 < w { nb[3] = u + 1; }
        for &v in nb.iter() {
            if v == usize::MAX || g[v] == b'#' { continue; }
            if dist[v] == -1 {
                dist[v] = dist[u] + 1;
                cnt[v] = cnt[u];
                q.push_back(v);
            } else if dist[v] == dist[u] + 1 {
                cnt[v] = (cnt[v] + cnt[u]) % M;
            }
        }
    }
    if dist[en] < 0 {
        println!("-1 0");
    } else {
        println!("{} {}", dist[en], cnt[en] % M);
    }
}
