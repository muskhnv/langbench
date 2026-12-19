---
title: Smallest topological order
tags: easy, graphs, heap
time_limit: 5
---
Order tasks so that every dependency comes first, choosing the lexicographically smallest valid order.

There are `n` tasks numbered `1..n` and `m` constraints `a b` meaning task `a` must come before task `b`. Constraints may repeat, and `a = b` is possible (which makes the order impossible).

## Input

The first line contains `n m` (1 ≤ n ≤ 200 000, 0 ≤ m ≤ 200 000). Then `m` lines `a b` (1 ≤ a, b ≤ n).

## Output

The lexicographically smallest valid order (compare orders at the first position where they differ, as integers: the smaller task number wins) as `n` numbers separated by single spaces, or `CYCLE` if no valid order exists.

### Example input
```text
5 4
1 3
2 3
3 4
5 4
```

### Example output
```text
1 2 3 5 4
```
