Use Kahn's algorithm with a min-heap so the smallest available task is always taken next.

1. Read all input at once and parse the numbers.
2. Build the adjacency list from the `m` constraints and count each task's in-degree. Duplicate edges are fine: each copy adds one to the in-degree and is removed once when its source is processed.
3. Push every task with in-degree 0 into a min-heap (`BinaryHeap` with `Reverse`).
4. Repeatedly pop the smallest task, append it to the order, and decrement the in-degree of each successor. Push any successor whose in-degree reaches 0.
5. If fewer than `n` tasks were output, a cycle exists, so print `CYCLE`. A self-loop `a = a` gives that task in-degree at least 1 that never drops to 0, so it is caught here too.
6. Otherwise print the order separated by single spaces.

Greedily taking the smallest available task at each step yields the lexicographically smallest order. The running time is O((n + m) log n).

```rust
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
```