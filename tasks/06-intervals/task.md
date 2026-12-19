---
title: Interval merge
tags: easy, sorting, integers
time_limit: 5
---
Merge half-open integer intervals.

Each interval `[l, r)` covers the integers `l ≤ x < r`. Two intervals that overlap or touch (`[1, 3)` and `[3, 5)`) merge into one.

## Input

The first line contains `n` (0 ≤ n ≤ 200 000). Then `n` lines `l r` with -10^18 ≤ l < r ≤ 10^18, in any order.

## Output

First the number `m` of merged intervals. Then `m` lines `l r`, sorted by `l`. Finally the total length of the union (the sum of `r - l` over merged intervals).

### Example input
```text
4
1 3
2 5
5 6
10 12
```

### Example output
```text
2
1 6
10 12
7
```
