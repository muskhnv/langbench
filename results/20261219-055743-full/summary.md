# Run 20261219-055743-full

Models: claude-opus-5-5@high, claude-haiku-5-5@high · samples per cell: 3 · max attempts: 3

Toolchains: python: Python 3.12.16; go: go version go1.27.5 linux/arm64; rust: rustc 1.100.0 (0ef1bc386 2026-11-09); c: C compiler: cc (Debian 14.2.0-19) 14.2.0; cpp: C++ compiler: c++ (Debian 14.2.0-19) 14.2.0; zig: Zig 0.17.1

## Overall

Percentages with 95% Wilson intervals. Samples of one task are correlated, so treat differences smaller than the intervals as noise. Python's build step only checks syntax, so its name and type errors show up as crashes, not compile errors.

| model | lang | n | pass@1 | solved@3 | rounds (solved) | 1st: compile err | 1st: crash/timeout | 1st: wrong | 1st: no/cut code | out tokens | excluded |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5@high | go | 48 | 100% (93–100) | 100% (93–100) | 1.00 | 0% | 0% | 0% | 0% | 9991 |  |
| claude-haiku-5-5@high | python | 48 | 100% (93–100) | 100% (93–100) | 1.00 | 0% | 0% | 0% | 0% | 7996 |  |
| claude-haiku-5-5@high | cpp | 48 | 98% (89–100) | 100% (93–100) | 1.02 | 0% | 0% | 2% | 0% | 12366 |  |
| claude-haiku-5-5@high | rust | 48 | 90% (78–95) | 100% (93–100) | 1.10 | 4% | 0% | 4% | 2% | 13457 |  |
| claude-haiku-5-5@high | c | 48 | 90% (78–95) | 98% (89–100) | 1.11 | 0% | 0% | 0% | 10% | 18462 |  |
| claude-haiku-5-5@high | zig | 48 | 17% (9–30) | 94% (83–98) | 2.09 | 69% | 2% | 0% | 12% | 27613 |  |
| claude-opus-5-5@high | python | 48 | 100% (93–100) | 100% (93–100) | 1.00 | 0% | 0% | 0% | 0% | 4250 |  |
| claude-opus-5-5@high | go | 48 | 100% (93–100) | 100% (93–100) | 1.00 | 0% | 0% | 0% | 0% | 4355 |  |
| claude-opus-5-5@high | cpp | 48 | 98% (89–100) | 100% (93–100) | 1.02 | 0% | 2% | 0% | 0% | 5270 |  |
| claude-opus-5-5@high | c | 48 | 98% (89–100) | 100% (93–100) | 1.02 | 0% | 2% | 0% | 0% | 7528 |  |
| claude-opus-5-5@high | rust | 48 | 96% (86–99) | 100% (93–100) | 1.06 | 4% | 0% | 0% | 0% | 6416 |  |
| claude-opus-5-5@high | zig | 48 | 90% (78–95) | 100% (93–100) | 1.10 | 8% | 0% | 0% | 2% | 12678 |  |

## Why attempts failed (all rounds)

| lang | compile errors | top categories | crashes/timeouts | top kinds |
|---|---|---|---|---|
| c | 1 | other 1 | 1 | segfault 1 |
| cpp | 0 | – | 1 | segfault 1 |
| rust | 4 | type 2, syntax 2 | 1 | panic 1 |
| zig | 47 | no_member 35, syntax 8, other 2, type 1, mutability 1 | 3 | panic 3 |

## Per task (first try / solved / samples)

| task | c | cpp | go | python | rust | zig |
|---|---|---|---|---|---|---|
| 01-word-freq | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 |
| 02-brackets | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 |
| 03-expr-eval | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 3/6/6 |
| 04-grid-paths | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 |
| 05-lru-cache | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 2/5/6 |
| 06-intervals | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 5/6/6 |
| 07-bank-ledger | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 3/5/6 |
| 08-csv-stats | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 |
| 09-topo-order | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 |
| 10-big-multiply | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 |
| 11-mini-interp | 4/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 5/6/6 | 3/6/6 |
| 12-regex | 5/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 4/6/6 | 1/6/6 |
| 13-json-canon | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 3/6/6 |
| 14-fs-tree | 6/6/6 | 5/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 3/6/6 |
| 15-rational-calc | 3/5/6 | 5/6/6 | 6/6/6 | 6/6/6 | 2/6/6 | 1/5/6 |
| 16-calendar | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 6/6/6 | 3/6/6 |
