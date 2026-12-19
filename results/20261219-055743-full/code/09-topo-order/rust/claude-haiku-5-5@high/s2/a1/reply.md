This uses Kahn's algorithm with a min-heap. Every task with no unmet dependencies goes into the heap, and the smallest one is always taken next, which gives the lexicographically smallest order. A self-loop `a = a` keeps that task's in-degree above zero forever, so it is caught as a cycle automatically. If fewer than `n` tasks are output, the program prints `CYCLE`.

```rust
use std::io::{self, Read, Write};
use std::collections::BinaryHeap;
use std::cmp::Reverse;

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut it = input.split_ascii_whitespace().map(|x| x.parse::<usize>().unwrap());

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

    let mut order: Vec<usize> = Vec::with_capacity(n);
    while let Some(Reverse(v)) = heap.pop() {
        order.push(v);
        for &w in &adj[v] {
            indeg[w] -= 1;
            if indeg[w] == 0 {
                heap.push(Reverse(w));
            }
        }
    }

    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    if order.len() < n {
        writeln!(out, "CYCLE").unwrap();
    } else {
        let s: Vec<String> = order.iter().map(|x| x.to_string()).collect();
        writeln!(out, "{}", s.join(" ")).unwrap();
    }
}
```