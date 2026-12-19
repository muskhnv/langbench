Use Kahn's algorithm with a min-heap so that the smallest available task is always placed next.

1. Read all input at once and parse it as integers.
2. Build adjacency lists from the constraints and count the in-degree of every task. A duplicate edge adds two edges and also increments the in-degree twice, so the counts stay consistent.
3. Push every task with in-degree 0 into a `BinaryHeap` wrapped in `Reverse`, which makes it pop the smallest number first.
4. Repeatedly pop the smallest task, append it to the order, and decrement the in-degree of each successor. Any successor that reaches 0 is pushed into the heap.
5. If fewer than `n` tasks were output, some tasks never became free, so print `CYCLE`. A self-loop `a = a` gives task `a` an in-degree it can never clear, so it is caught by the same check.

Picking the smallest available task at each step gives the lexicographically smallest order. Any valid order must start with a task that is currently free, so choosing the smallest free one is always best. The same argument then applies to the remaining tasks.

The running time is O((n + m) log n).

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
```