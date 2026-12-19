use std::cmp::Reverse;
use std::collections::BinaryHeap;
use std::fmt::Write as _;
use std::io::{self, Read, Write};

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut nums = input.split_ascii_whitespace().map(|x| x.parse::<usize>().unwrap());
    let n = nums.next().unwrap();
    let m = nums.next().unwrap();
    let edges: Vec<(usize, usize)> = (0..m).map(|_| (nums.next().unwrap(), nums.next().unwrap())).collect();

    // Compressed adjacency (CSR): successors of a are adj[start[a]..start[a + 1]].
    let mut start = vec![0usize; n + 2];
    let mut indeg = vec![0u32; n + 1];
    for &(a, b) in &edges {
        start[a + 1] += 1;
        indeg[b] += 1;
    }
    for i in 1..start.len() {
        start[i] += start[i - 1];
    }
    let mut fill = start.clone();
    let mut adj = vec![0usize; m];
    for &(a, b) in &edges {
        adj[fill[a]] = b;
        fill[a] += 1;
    }

    let mut heap: BinaryHeap<Reverse<usize>> = (1..=n).filter(|&v| indeg[v] == 0).map(Reverse).collect();
    let mut order = Vec::with_capacity(n);
    while let Some(Reverse(v)) = heap.pop() {
        order.push(v);
        for &u in &adj[start[v]..start[v + 1]] {
            indeg[u] -= 1;
            if indeg[u] == 0 {
                heap.push(Reverse(u));
            }
        }
    }

    let mut out = String::new();
    if order.len() < n {
        out.push_str("CYCLE\n");
    } else {
        for (i, v) in order.iter().enumerate() {
            if i > 0 {
                out.push(' ');
            }
            write!(out, "{v}").unwrap();
        }
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
