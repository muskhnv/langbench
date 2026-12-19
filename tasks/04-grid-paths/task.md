---
title: Shortest grid paths
tags: easy, graphs, bfs, modular
time_limit: 5
---
Find the length of the shortest path in a grid and the number of distinct shortest paths.

The grid has `H` rows and `W` columns. Cells are `.` (free), `#` (wall), `S` (start) or `E` (end); `S` and `E` are free cells and each appears exactly once. From a cell you can move up, down, left or right to a free cell inside the grid. The path length is the number of moves.

## Input

The first line contains `H W` (1 ≤ H, W ≤ 1000, H·W ≥ 2). Then `H` lines of exactly `W` characters.

## Output

Print `L C`, where `L` is the length of a shortest path from `S` to `E` and `C` is the number of distinct shortest paths modulo 1 000 000 007. If `E` is unreachable, print `-1 0`.

### Example input
```text
3 4
S..#
.#..
...E
```

### Example output
```text
5 3
```
