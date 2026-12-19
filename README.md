# langbench

**Which programming language do LLMs write best?**

langbench gives a model the same programming tasks in Python, Go, Rust, C, C++ and Zig, builds and runs what it writes, and feeds compiler errors and failing tests back, the way coding agents actually work. It measures not only *whether* the model gets there, but *how many rounds it takes* and *why* attempts fail (borrow checker, type errors, unknown stdlib APIs, segfaults, timeouts...).

The goal is evidence for a practical question: which language features help or hurt LLM-written code?

## How it works

```
task statement ─► model ─► code ─► build ─► tests ─► pass ✓
                    ▲                 │        │
                    └── compiler errors / failing test (input, expected, got)
```

- **Tasks** are stdin → stdout programs, so one test suite works for every language. Each task targets a skill: parsing, error handling, exact integer and money arithmetic, graph algorithms, data structures with tricky ownership, big numbers.
- **Every sample** is a fresh conversation: up to `--max-attempts` rounds, where each new round receives the compiler output (classified) or the first failing test.
- **The system prompt** gives the exact toolchain version and build command, so e.g. Zig is judged against the Zig actually installed.
- **Everything is recorded**: every reply and source file, build logs, tokens, latency, and a category for every failure.

### Metrics

| metric | meaning |
|---|---|
| `pass@1` | solved on the first try, no feedback (reported with a 95% Wilson interval) |
| `solved@k` | solved within k rounds of feedback |
| `rounds (solved)` | average rounds needed, for solved samples |
| `1st: compile err / crash / wrong / no-cut code` | how the first attempt failed (`no/cut code`: no code block, or the reply hit the output limit) |
| `excluded` | samples without a score (API error after ~16 min of retries, refusal, harness error); finish them with `--resume` |
| compile categories | `syntax`, `unresolved` (undeclared name, missing import/header, link error), `type`, `borrow`, `lifetime`, `mutability`, `unused` (Go and Zig reject unused variables), `no_member` (method or field that doesn't exist: often a hallucinated stdlib API, but also a wrong member of the program's own type) |
| runtime categories | the same names in every language: `panic` (Rust/Go/Zig panic), `exception` (uncaught Python exception), `stack_overflow`, `segfault`, `abort`, `trap`, `fatal` (Go), `timeout`, `output_limit`, ... |

## Tasks

Two suites, selectable by tag (`--tasks easy`, `--tasks hard`). The easy suite checks basic fluency; current frontier models solve nearly all of it, so it mostly separates languages by how often the first attempt compiles. The hard suite is where models and languages actually differ.

**easy**

| id | stresses |
|---|---|
| 01-word-freq | strings, hash maps, sorting with tie-breaks, 4 MB input |
| 02-brackets | stack, string escapes, precise error reporting |
| 03-expr-eval | recursive-descent parsing, C-style integer division, error precedence |
| 04-grid-paths | BFS, counting paths modulo a prime (64-bit overflow trap) |
| 05-lru-cache | linked structure + hash map (painful under strict ownership), performance |
| 06-intervals | sorting, 64-bit edge values |
| 07-bank-ledger | exact decimal money, ordered validation rules |
| 08-csv-stats | stateful CSV parsing with quotes and embedded newlines |
| 09-topo-order | priority queue (C has none in its stdlib) |
| 10-big-multiply | arbitrary precision (only some stdlibs have it) |

**hard**

| id | stresses |
|---|---|
| 11-mini-interp | a whole interpreter: lexer, parser, static checks, scopes, functions, exact error kinds and line numbers (110 tests) |
| 12-regex | regex parser + matcher with linear-time guarantees (performance tests defeat backtracking), invalid-pattern rules |
| 13-json-canon | strict JSON validation with byte offsets, UTF-8, `\u` surrogate pairs, canonical number and key ordering (99 tests) |
| 14-fs-tree | tree of directories with parent links, moves and recursive copies, path resolution, ordered error checks |
| 15-rational-calc | exact rationals over arbitrary-precision integers, fast gcd required, rounding to K digits |
| 16-calendar | proleptic Gregorian arithmetic over years 0001–9999, ISO weeks, month-end clamping, workdays with holidays (stepping day by day is too slow) |

Each task directory holds `task.md` (the exact statement the model sees), `reference.py` (a Python reference solution), and `gen.py` (a deterministic test generator). `build-tests` also checks that the examples in each statement match the reference.

## Results (2026-12-19)

576 samples: 16 tasks × 6 languages × 2 models × 3 samples, effort `high`, up to 3 attempts, at most 64,000 output tokens per reply (thinking included), Docker image `langbench-toolchains:2026.12`. API cost: about $45, plus $0.58 for the extra Zig run. Nothing was excluded.

| language | Opus 5.5 pass@1 | Opus solved@3 | Opus output tokens, hard suite | Haiku 5.5 pass@1 | Haiku solved@3 |
|---|---|---|---|---|---|
| Python | 100% (93–100) | 100% | 9.4k | 100% (93–100) | 100% |
| Go | 100% (93–100) | 100% | 9.2k | 100% (93–100) | 100% |
| C++ | 98% (89–100) | 100% | 11.8k | 98% (89–100) | 100% |
| Rust | 96% (86–99) | 100% | 14.6k | 90% (78–95) | 100% |
| C | 98% (89–100) | 100% | 17.0k | 90% (78–95) | 98% |
| Zig | 90% (78–95) | 100% | 27.9k | 17% (9–30) | 94% |

Tokens are the mean per sample, over all attempts, including thinking.

![First-try success by language for Haiku 5.5 and Opus 5.5](assets/first-try.png)

- **For Opus, pass@1 does not separate the languages**: apart from Zig, the gaps are one or two samples out of 48. Cost does separate them.
- **Haiku's Zig result is mostly about the Zig release**, see below.
- **Some failures are the token limit, not wrong code.** 13 first replies hit the 64,000-token cap and count as failed: 5 of Haiku's 5 first-try misses in C, 1 of 5 in Rust, 6 of 40 in Zig, and 1 of Opus's 5 in Zig. Every Haiku C program that was finished on the first try was correct. All are on 11-mini-interp and 15-rational-calc, the two longest programs. The cap is the same for every language, so it penalises languages that need more code.
- **The standard library drives cost.** On 15-rational-calc (big integers), Opus needs 5.5k tokens in Go, which has `math/big`, and 31k in Rust or C.

### Why Zig fails, and what an older Zig changes

Zig 0.17.1 came out on 2026-11-02, weeks before this run, and Zig is still pre-1.0: releases change the language and the standard library. Of Haiku's 40 failed first attempts, 28 call APIs that 0.17 no longer has (`std.posix.write`, `std.fs.File`) and 4 use the `**` array-repeat operator, which 0.17.1 rejects (the compiler reports it as a whitespace error around `*`). 3 of Opus's 5 are also `**`. The prompt names the compiler version, but Haiku writes for an older one.

Two checks with Haiku on Zig 0.15.2 (October 2025):

| | pass@1 | solved@3 |
|---|---|---|
| Zig 0.17.1, as in the table above | 17% (9–30) | 94% |
| the same first attempts, rebuilt with 0.15.2 (`tools/replay.py`, no model calls) | 67% (32 of 48) | |
| a new run that asks for 0.15.2 | 69% (55–80) | 98% |

So the release explains most of the gap, not all of it. 15 first attempts still fail in the new run:

- 6 hit the 64,000-token cap (11-mini-interp and 15-rational-calc);
- 4 print signed numbers with `{d:0>2}`, which gives `+3` instead of `03`;
- 3 use `std.AutoHashMap` for the LRU cache. It leaves a tombstone for every removed key, so a steady mix of inserts and removals gets slower and slower: the largest test takes 42 s, and 0.07 s with `std.AutoArrayHashMap` instead;
- 2 call a method that doesn't exist.

We ran only Haiku on 0.15.2. Opus's recorded first attempts go from 43 to 46 of 48 when rebuilt with it. The replay reports for 0.14.1, 0.15.2 and 0.16.0 are next to the main run's data.

### Does a two-page reference sheet help?

Yes. The same run on Zig 0.17.1, with a [974-word sheet](notes/zig-0.17.md) about the current Zig appended to the system prompt (`--notes zig=notes/zig-0.17.md`):

| Haiku 5.5 | pass@1 | solved@3 |
|---|---|---|
| Zig 0.17.1, no sheet | 17% (9–30) | 94% |
| Zig 0.15.2, no sheet | 69% (55–80) | 98% |
| Zig 0.17.1, with the sheet | 77% (63–87) | 100% |

The sheet was written by a separate Claude session that was told not to look at this repository: it got no tasks, results or earlier failures, only the job of covering Zig 0.17 for command-line programs. It was fixed before the run, and the run was done once. The difference between 69% and 77% is within noise; the one between 17% and 77% is not.

Of the 11 first attempts that still failed, 6 hit the token cap. Three did something the sheet says is an error (`**`, or `/` on signed integers), and 2 printed signed numbers with a `+`, a trap the sheet also names. So a sheet in the prompt helps a lot but is not always followed. Data: [results/20261219-100034-haiku-zig0.17-notes](results/20261219-100034-haiku-zig0.17-notes/).

This shows that a sheet can update a model on a language it mostly knows. It does not show that a model can learn an unknown language this way.

### Limits

- 16 single-file stdin/stdout tasks. This says nothing about large codebases, third-party libraries or editing existing code.
- Two models from one vendor, one effort level, one token cap.
- The 3 samples of a task are correlated, so the real uncertainty is wider than the intervals.
- Two tasks (10 and 15) need big integers, which Python and Go have in the standard library and the others don't. That is a real advantage of those languages, but the size of the gap depends on how many such tasks are in the set.
- The tasks were written with Claude and are judged on Claude models (see [Who wrote this](#who-wrote-this)).

### Raw data

Everything is in the repository: every reply, program, build log and token count of [the main run](results/20261219-055743-full/) and [the Zig 0.15.2 run](results/20261219-090433-haiku-zig0.15.2/). The chart is drawn from it by `tools/chart.py`.

One caveat: when these runs were made, the test generator of 13-json-canon depended on Python's per-process string hashing, so its tests could not be regenerated exactly. All samples were judged on the same files, which are kept in `results/archived-tests/`. The generator is fixed now, and the recorded first attempts give the same results on the new tests.

## Who wrote this

langbench was built with Claude Code: the harness, the task statements, the references, the test generators and the known-good solutions were written by Claude, directed by a human. The "blind" solutions below came from separate Claude sessions that saw only the statement. They catch ambiguous wording and slips in the reference, but a misconception shared by Claude models could pass both. If you find a wrong expected output or an unclear statement, please open an issue.

## Quick start

Requires Python ≥ 3.10 and the toolchains you want to compare (`langbench doctor` shows what's installed).

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e '.[claude]'
langbench build-tests            # generate tests/ for every task (~5 s)
langbench doctor                 # which toolchains are available
```

Check the harness offline with the mock model (it replays the known-good solutions in `tasks/*/solutions/`; `mock-flaky` sends broken code first to exercise the repair loop), and run the harness's own tests:

```bash
langbench run --model mock,mock-flaky --lang python,c,cpp,rust,zig --samples 1   # add go if installed
python -m unittest discover harness_tests
```

### Pinned toolchains in Docker (recommended for published results)

`docker/Dockerfile` pins the toolchains (Python 3.12.16, Go 1.27.5, Rust 1.100.0, GCC 14.2 from Debian trixie, Zig 0.17.1) and checks the Go, Rust and Zig archives against a SHA-256, so anyone can build and test code in the same environment. Model replies are sampled, so a new run gives similar numbers, not identical ones. The published runs used linux/arm64; the image also supports linux/amd64. With `--docker`, the harness still runs on your machine (it talks to the model API), but every build and test runs in one container per run:

- no network for model-written code;
- a memory limit (`--docker-memory`, default 8g, shared by parallel jobs);
- your own uid, so result files stay yours;
- the same sandbox code as local mode, so CPU-time limits are measured the same way.

The image ID is recorded in `config.json`.

```bash
docker build -t langbench-toolchains:2026.12 docker/
langbench doctor --docker langbench-toolchains:2026.12
langbench run --docker langbench-toolchains:2026.12 --model claude-opus-5-5 --lang all --samples 3
```

Another Zig release, as in the 0.15.2 run:

```bash
docker build -t langbench-toolchains:2026.12-zig0.15.2 -f docker/Dockerfile.zig docker/
langbench run --docker langbench-toolchains:2026.12-zig0.15.2 --model claude-haiku-5-5 --lang zig --samples 3
python tools/replay.py results/20261219-055743-full --lang zig --docker langbench-toolchains:2026.12-zig0.15.2
```

The known-good Zig solutions are written for 0.17.1, so the mock model only works with the main image.

On macOS, Docker runs in a VM (Colima or Docker Desktop), and the repository must be in a directory shared with it; your home directory is shared by default. With Colima: `colima start langbench --cpu 6 --memory 8`.

### Running against a model

Real run (Claude credentials: `ant auth login`, or set `ANTHROPIC_API_KEY`):

```bash
langbench run --model claude-opus-5-5 --lang python,go,rust,c,cpp,zig --samples 3 --max-attempts 3
langbench report results/<run-dir>
```

Useful flags: `--tasks parsing,graphs` (ids or tags), `--effort low|medium|high|xhigh|max`, `--notes zig=FILE` (append a reference sheet to one language's prompt), `--jobs 8`, `--label my-run`.

If a run is interrupted (Ctrl-C, network, rate limits), continue it with `langbench run --resume results/<run-dir>`: finished samples are kept, API errors and unfinished samples run again, and the toolchain versions must match the original run.

Output in `results/<timestamp>/`:

- `summary.md` / `summary.json`: the tables;
- `attempts.jsonl`: one row per model round (status, error category, first error line, tokens, latency);
- `samples.jsonl`: one row per sample (final result, rounds used);
- `code/<task>/<lang>/<model>/s<k>/a<n>/`: every reply, source file and build log.

## Methodology notes

- **Same tasks, same tests, same prompt template** for every language; the toolchain line (version and build command) changes, and two languages get one line about the build: Go is told to use `package main`, Rust that there is no Cargo. Nothing else is hinted, and no local paths reach the prompt. The exact prompts are in each run's `config.json`.
- **Toolchain facts matter.** Locally on macOS, `c++` is Apple clang with libc++, so `#include <bits/stdc++.h>` (a GCC-only header) fails to compile, while in the Docker image (GCC) it works. Results are only comparable on the same toolchains. Publish runs made with `--docker`, together with their `config.json` (image ID, versions, prompts, task fingerprints).
- **Statistics.** Use at least 3 samples per cell (`--samples`), and compare languages by their intervals rather than by point estimates. With 16 tasks × 3 samples, a difference of a few percentage points is noise.
- **Strict judging**: output must match after trimming trailing whitespace, and the program must exit with status 0. Tests run in order and stop at the first failure.
- **Feedback shows the failing test** (input, expected and actual output), like a developer running tests locally. So `solved@k` measures "can fix a concrete failing case", while `pass@1` is the clean blind score. Quote `pass@1` when the question is "does it get it right".
- **Safety checks where the language has them.** Rust is built with `-C overflow-checks=on` and Zig with `ReleaseSafe`, so overflow and out-of-bounds access abort with a message in both. C and C++ have no such checks: there, the same bug is a silent wrong answer or a crash. That difference is part of what's measured.
- **Only the standard library.** Python runs isolated (`-I -S`, no site-packages), Rust has no Cargo, Go builds a single file without modules.
- **Feedback is scrubbed** of local paths and the user name before it goes back to the model.
- **Refusals are not retried on another model.** They are recorded as their own outcome and excluded from scores, so a run never silently mixes models.
- **Time limits are CPU time, the same for every language** (5 s per test by default). Wall time is only a backstop (3× the limit). A test that runs out of time is run once more, and counts as a timeout only if it is too slow twice, because CPU time still varies with machine load (in a VM on Apple Silicon, parallel jobs can land on efficiency cores). Each test records its CPU time (`max_cpu` in `attempts.jsonl`), so near-misses can be audited. Each new binary gets one warm-up launch first (macOS charges ~0.3 s on a binary's first start). Program I/O goes through a private temp directory, never a shared mount, so file-system overhead isn't charged to the program.
- **Job order is shuffled** (fixed seed), so provider throttling and machine load don't line up with one model or language.
- **Replies are capped at 64,000 output tokens**, thinking included (`max_tokens_per_reply` in `config.json`). A reply that hits the cap is a failed attempt, reported as `no/cut code`.
- **Effort is fixed per run** (`--effort`, default `high`) and recorded in the model name, e.g. `claude-opus-5-5@high`.

## How the benchmark itself is validated

A benchmark is only as good as its tests. Every task goes through four checks:

1. **Examples match the reference.** `langbench build-tests` fails if any example in a statement disagrees with `reference.py`.
2. **Blind second implementation.** Each task was solved again in C++ (for 14-fs-tree, in C) by a separate Claude session from `task.md` alone, without seeing the reference, and that solution passes every test (in `tasks/*/solutions/`). Any disagreement would mean an ambiguous statement or a wrong reference. The fixes those reviews suggested are folded into the statements.
   Every task also has a known-good solution in C, C++, Go, Rust and Zig (`tasks/*/solutions/`), all well within the time limit (in the Docker image, with 6 jobs in parallel, the slowest test of any known-good compiled solution takes 0.12 s of CPU time against a 5 s limit). That proves each task is solvable in each language with the standard library alone, and the mock model replays them to test the harness end to end.
3. **Mutation testing.** `python tools/mutants.py` injects typical model mistakes into the reference (floor instead of truncating division, a forgotten `% MOD`, money in floating point, wrong order of error checks, `""` not unescaped in CSV, a FIFO queue instead of a min-heap, `-0`, 32/64-bit overflow, ...). Every mutant must fail at least one test; the only allowed survivors are mutants the statement makes equivalent (listed in the script).
4. **Fair performance tests.** Time limits are the same for every language, so the large tests are sized so that:
   - the Python reference runs at least 10× under the limit (slowest test: 0.42 s of 5 s), so idiomatic Python is never punished for interpreter speed;
   - the obvious quadratic approach fails *even in C* (linear-search word counting: > 60 s; array-scan LRU: 23 s; O(n²) topological sort: 28 s; a cubic gcd in 15-rational-calc: 29 s, while plain Euclid or binary gcd take 0.11 s), so no language gets away with a weaker algorithm.

Run all of it with:

```bash
langbench build-tests && python tools/mutants.py
langbench run --model mock --lang all --samples 1 --docker langbench-toolchains:2026.12   # every known-good solution
python -m unittest discover harness_tests   # Docker tests run when the image is present
```

## Adding things

- **A language**: add a `Language` entry in `langbench/languages.py` (build and run commands, code-fence tags, prompt notes) and, optionally, error rules in `langbench/errors.py`.
- **A model provider**: write a class with `generate(system, messages, task=..., lang=...) -> Reply` in `langbench/models.py` and register it in `make_model`.
- **A task**: create `tasks/NN-name/` with `task.md`, `reference.py` (`solve(input) -> output`) and `gen.py` (`cases() -> list[str]`), then run `langbench build-tests`.

## Safety

Model-written code runs on your machine. The runner limits CPU time and output size, kills the whole process group after every run, and passes only a minimal environment (no API keys) to child processes, but **this is not a sandbox** and there is no memory limit. For large or untrusted runs, use `--docker` (no network, memory limit), or a throwaway VM.

## License

[MIT](LICENSE)
