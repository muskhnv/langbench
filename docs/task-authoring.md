# Writing a langbench task

A task is a stdin → stdout program spec that every language is judged on with the same tests. A bad task (ambiguous wording, a wrong reference, weak tests, unfair limits) poisons every number built on it, so each task has to clear the bar below. Look at `tasks/03-expr-eval/` and `tasks/07-bank-ledger/` for the format.

## Files

```
tasks/NN-name/
  task.md       frontmatter + the statement the model sees (verbatim)
  reference.py  def solve(data: str) -> str   (+ `if __name__ == "__main__"` runner)
  gen.py        def cases() -> list[str]      (deterministic test inputs)
  mutants.py    MUTANTS = [(name, [(old, new), ...]), ...]
  solutions/    known-good main.{c,cpp,go,rs,zig}
  tests/        generated: NN.in / NN.out  (langbench build-tests)
```

`task.md` frontmatter:

```
---
title: Short title
tags: comma, separated, skills
time_limit: 5
---
```

## The statement

- **Two careful, independent implementations must agree byte for byte.** Every rule a test depends on is written down: formats, ordering, tie-breaks, error precedence, what happens at the edges (empty input, zero, maximum sizes, missing trailing newline).
- **Traps are stated plainly.** A hard task has many rules, not hidden ones. If C-style division matters, say "truncates toward zero" with an example. Never rely on "the obvious reading".
- **Limits are explicit**: input sizes, value ranges, nesting depth, and guarantees such as "every intermediate value fits in 64 bits".
- **At least one example** in `### Example input` / `### Example output` blocks with ```` ```text ```` fences. `build-tests` fails if an example disagrees with the reference.
- **Language-neutral.** No Python-isms ("like `str.split()`"), no library names. Describe behaviour, not implementation.
- **Input is ASCII** unless the task is about text encoding; then it is valid UTF-8 and the statement says so. Never `\r`. Lines end with `\n`.

## The reference

- Python ≥ 3.10, standard library only, written for clarity and correctness.
- Fast: every test under 0.5 s of CPU with python3.12, so idiomatic Python solutions are never judged on interpreter speed.
- It defines the truth, so it must follow the statement literally. Where the statement is silent, fix the statement, not the reference.

## The tests (`gen.py`)

- Deterministic: `random.Random(<seed>)`, and never iterate over a `set` of strings: its order changes between Python processes.
- **Small handwritten edge cases first.** Tests run in order and the first failure is shown to the model as feedback, so a small failing case is far more useful than a 5 MB one.
- Then random and stress tests. Total size of all `.in` files under 10 MB.
- Every rule in the statement should be exercised by at least one test.

## Mutants (`mutants.py`)

8–12 plausible model mistakes, each an exact text replacement in `reference.py` (`old` must occur exactly once). Examples: wrong tie-break, off-by-one at a boundary, floor instead of truncating division, a check done in the wrong order, overflow at 32 or 64 bits, an edge case skipped. `python tools/mutants.py NN-name` must report every mutant killed. A mutant that cannot be killed because the statement rules out the inputs that would expose it goes in `EXPECTED_SURVIVORS = {name}`, with a comment saying why.

## Fair performance

Time limits are CPU time and the same for every language (5 s by default).

- If speed is not the point, keep inputs small enough that any sensible algorithm passes everywhere.
- If it is, size the big tests so that the intended algorithm in Python is at least 10× under the limit, **and** the naive algorithm fails even in C (write it, `cc -O2`, measure). A test that only Python fails measures interpreter speed, not the model.

## Checklist

```bash
python -m langbench build-tests --tasks NN-name     # also checks the examples
python tools/mutants.py NN-name                     # every mutant killed
python -m langbench run --model mock --lang python --tasks NN-name --samples 1
```

Then, before the task is used for results: a blind solution written from `task.md` alone must pass every test (any mismatch means the statement is ambiguous or the reference is wrong), and known-good solutions in every language must pass within the limit.
