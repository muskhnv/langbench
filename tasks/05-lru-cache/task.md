---
title: LRU cache
tags: easy, data-structures, ownership, hashing
time_limit: 5
---
Simulate a least-recently-used (LRU) cache.

The cache holds at most `C` key/value pairs. Keys and values are 64-bit signed integers. Operations:

- `PUT k v`: if `k` is in the cache, set its value to `v`. Otherwise, if the cache is full, first evict the least recently used key and print `EVICT <key>`; then insert `k` with value `v`. Either way `k` becomes the most recently used key.
- `GET k`: if `k` is in the cache, print its value and make `k` the most recently used key. Otherwise print `NONE`.

After all operations print one more line: `STATE` followed by the keys currently in the cache, from most to least recently used, separated by single spaces (just `STATE` if the cache is empty).

## Input

The first line contains `C Q` (1 ≤ C ≤ 200 000, 0 ≤ Q ≤ 500 000). Then `Q` lines, each one operation.

## Output

The lines printed by the operations, then the `STATE` line. `PUT` prints nothing unless it evicts.

### Example input
```text
2 7
PUT 1 10
PUT 2 20
GET 1
PUT 3 30
GET 2
PUT 1 11
GET 1
```

### Example output
```text
10
EVICT 2
NONE
11
STATE 1 3
```
