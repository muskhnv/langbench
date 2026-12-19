use std::io::*;
use std::collections::BinaryHeap;
use std::cmp::Reverse;

fn main() {
    let mut s = String::new();
    stdin().read_to_string(&mut s).unwrap();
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
    let mut h = BinaryHeap::new();
    for i in 1..=n {
        if indeg[i] == 0 {
            h.push(Reverse(i));
        }
    }
    let mut res = Vec::with_capacity(n);
    while let Some(Reverse(u)) = h.pop() {
        res.push(u);
        for &v in &adj[u] {
            indeg[v] -= 1;
            if indeg[v] == 0 {
                h.push(Reverse(v));
            }
        }
    }
    let mut out = String::new();
    if res.len() < n {
        out.push_str("CYCLE\n");
    } else {
        let strs: Vec<String> = res.iter().map(|x| x.to_string()).collect();
        out.push_str(&strs.join(" "));
        out.push('\n');
    }
    stdout().write_all(out.as_bytes()).unwrap();
}
