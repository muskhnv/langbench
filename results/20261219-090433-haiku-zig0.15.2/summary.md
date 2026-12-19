# Run 20261219-090433-haiku-zig0.15.2

Models: claude-haiku-5-5@high · samples per cell: 3 · max attempts: 3

Toolchains: zig: Zig 0.15.2

## Overall

Percentages with 95% Wilson intervals. Samples of one task are correlated, so treat differences smaller than the intervals as noise. Python's build step only checks syntax, so its name and type errors show up as crashes, not compile errors.

| model | lang | n | pass@1 | solved@3 | rounds (solved) | 1st: compile err | 1st: crash/timeout | 1st: wrong | 1st: no/cut code | out tokens | excluded |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5@high | zig | 48 | 69% (55–80) | 98% (89–100) | 1.32 | 4% | 6% | 8% | 12% | 20844 |  |

## Why attempts failed (all rounds)

| lang | compile errors | top categories | crashes/timeouts | top kinds |
|---|---|---|---|---|
| zig | 4 | no_member 2, other 1, type 1 | 3 | timeout 3 |

## Per task (first try / solved / samples)

| task | zig |
|---|---|
| 01-word-freq | 2/3/3 |
| 02-brackets | 3/3/3 |
| 03-expr-eval | 3/3/3 |
| 04-grid-paths | 3/3/3 |
| 05-lru-cache | 0/3/3 |
| 06-intervals | 3/3/3 |
| 07-bank-ledger | 2/3/3 |
| 08-csv-stats | 3/3/3 |
| 09-topo-order | 3/3/3 |
| 10-big-multiply | 2/3/3 |
| 11-mini-interp | 0/3/3 |
| 12-regex | 3/3/3 |
| 13-json-canon | 3/3/3 |
| 14-fs-tree | 3/3/3 |
| 15-rational-calc | 0/2/3 |
| 16-calendar | 0/3/3 |
