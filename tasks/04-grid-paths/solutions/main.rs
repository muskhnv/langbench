use std::collections::VecDeque;
use std::io::{self, Read};

const MOD: u32 = 1_000_000_007;
const UNSEEN: u32 = u32::MAX;

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let mut lines = data.split(|&b| b == b'\n');
    let header = std::str::from_utf8(lines.next().unwrap()).unwrap();
    let mut dims = header.split_ascii_whitespace().map(|x| x.parse::<usize>().unwrap());
    let (h, w) = (dims.next().unwrap(), dims.next().unwrap());

    let mut grid = Vec::with_capacity(h * w);
    for row in lines.take(h) {
        grid.extend_from_slice(&row[..w]);
    }
    let start = grid.iter().position(|&c| c == b'S').unwrap();
    let end = grid.iter().position(|&c| c == b'E').unwrap();

    let mut dist = vec![UNSEEN; h * w];
    let mut ways = vec![0u32; h * w];
    dist[start] = 0;
    ways[start] = 1;
    let mut queue = VecDeque::from([start]);

    while let Some(v) = queue.pop_front() {
        let (r, c) = (v / w, v % w);
        let neighbors = [
            (r > 0).then(|| v - w),
            (r + 1 < h).then(|| v + w),
            (c > 0).then(|| v - 1),
            (c + 1 < w).then(|| v + 1),
        ];
        for u in neighbors.into_iter().flatten() {
            if grid[u] == b'#' {
                continue;
            }
            if dist[u] == UNSEEN {
                dist[u] = dist[v] + 1;
                ways[u] = ways[v];
                queue.push_back(u);
            } else if dist[u] == dist[v] + 1 {
                ways[u] = (ways[u] + ways[v]) % MOD;
            }
        }
    }

    if dist[end] == UNSEEN {
        println!("-1 0");
    } else {
        println!("{} {}", dist[end], ways[end]);
    }
}
