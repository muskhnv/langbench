Use Kahn's algorithm with a min-heap: at each step, output the smallest task whose dependencies are all done.

- Build adjacency lists and in-degrees. Duplicate edges are fine: each copy adds one to the in-degree and is removed once when its source is popped.
- A self-loop `a a` gives task `a` an in-degree that never reaches 0, so it is never popped. That leaves fewer than `n` tasks output, which reports `CYCLE`.
- If fewer than `n` tasks are popped in total, print `CYCLE`.
- Read input quickly by loading all of stdin at once, and build the output in a single string.

```rust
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
    for v in 1..=n {
        if indeg[v] == 0 {
            h.push(Reverse(v));
        }
    }
    let mut order = Vec::with_capacity(n);
    while let Some(Reverse(u)) = h.pop() {
        order.push(u);
        for &w in &adj[u] {
            indeg[w] -= 1;
            if indeg[w] == 0 {
                h.push(Reverse(w));
            }
        }
    }
    let mut out = String::new();
    if order.len() < n {
        out.push_str("CYCLE\n");
    } else {
        let v: Vec<String> = order.iter().map(|x| x.to_string()).collect();
        out.push_str(&v.join(" "));
        out.push('\n');
    }
    stdout().write_all(out.as_bytes()).unwrap();
}
```