# Run 20261219-100034-haiku-zig0.17-notes

Models: claude-haiku-5-5@high · samples per cell: 3 · max attempts: 3

Toolchains: zig: Zig 0.17.1

## Overall

Percentages with 95% Wilson intervals. Samples of one task are correlated, so treat differences smaller than the intervals as noise. Python's build step only checks syntax, so its name and type errors show up as crashes, not compile errors.

| model | lang | n | pass@1 | solved@3 | rounds (solved) | 1st: compile err | 1st: crash/timeout | 1st: wrong | 1st: no/cut code | out tokens | excluded |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5@high | zig | 48 | 77% (63–87) | 100% (93–100) | 1.27 | 6% | 0% | 4% | 12% | 20273 |  |

## Why attempts failed (all rounds)

| lang | compile errors | top categories | crashes/timeouts | top kinds |
|---|---|---|---|---|
| zig | 4 | other 2, syntax 1, unused 1 | 0 | – |

## Per task (first try / solved / samples)

| task | zig |
|---|---|
| 01-word-freq | 3/3/3 |
| 02-brackets | 3/3/3 |
| 03-expr-eval | 3/3/3 |
| 04-grid-paths | 3/3/3 |
| 05-lru-cache | 3/3/3 |
| 06-intervals | 3/3/3 |
| 07-bank-ledger | 1/3/3 |
| 08-csv-stats | 3/3/3 |
| 09-topo-order | 3/3/3 |
| 10-big-multiply | 3/3/3 |
| 11-mini-interp | 0/3/3 |
| 12-regex | 2/3/3 |
| 13-json-canon | 3/3/3 |
| 14-fs-tree | 3/3/3 |
| 15-rational-calc | 0/3/3 |
| 16-calendar | 1/3/3 |
