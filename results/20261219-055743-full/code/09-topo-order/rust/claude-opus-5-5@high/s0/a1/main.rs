use std::io::{self, Read, Write};
use std::collections::BinaryHeap;
use std::cmp::Reverse;

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace().map(|x| x.parse::<usize>().unwrap());
    let n = it.next().unwrap();
    let m = it.next().unwrap();
    let mut adj: Vec<Vec<usize>> = vec![Vec::new(); n + 1];
    let mut indeg = vec![0usize; n + 1];
    for _ in 0..m {
        let a = it.next().unwrap();
        let b = it.next().unwrap();
        adj[a].push(b);
        indeg[b] += 1;
    }
    let mut heap = BinaryHeap::new();
    for v in 1..=n {
        if indeg[v] == 0 {
            heap.push(Reverse(v));
        }
    }
    let mut order = Vec::with_capacity(n);
    while let Some(Reverse(u)) = heap.pop() {
        order.push(u);
        for &w in &adj[u] {
            indeg[w] -= 1;
            if indeg[w] == 0 {
                heap.push(Reverse(w));
            }
        }
    }
    let stdout = io::stdout();
    let mut out = stdout.lock();
    if order.len() < n {
        writeln!(out, "CYCLE").unwrap();
    } else {
        let strs: Vec<String> = order.iter().map(|x| x.to_string()).collect();
        writeln!(out, "{}", strs.join(" ")).unwrap();
    }
}
