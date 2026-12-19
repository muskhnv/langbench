"""Mutation testing for the task suites.

Each mutant is the reference solution with one plausible bug injected (the kind
of mistake a model makes). A good test suite "kills" every mutant: at least one
test must fail. Survivors point to missing tests.

    python tools/mutants.py            # all tasks
    python tools/mutants.py 03-expr-eval

Mutants live here for the first tasks, or in tasks/<id>/mutants.py as
`MUTANTS = [(name, [(old, new), ...]), ...]` (optional `EXPECTED_SURVIVORS = {name, ...}`).
"""

from __future__ import annotations

import multiprocessing
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from langbench.tasks import TASKS_DIR, normalize  # noqa: E402

M = dict[str, list[tuple[str, list[tuple[str, str]]]]]

MUTANTS: M = {
    "01-word-freq": [
        ("ties by first appearance", [("key=lambda kv: (-kv[1], kv[0])", "key=lambda kv: -kv[1]")]),
        ("case-sensitive words", [("w.lower() for w in", "w for w in")]),
        ("digits are word chars", [('r"[A-Za-z]+"', 'r"[A-Za-z0-9]+"')]),
        ("apostrophes are word chars", [('r"[A-Za-z]+"', "r\"[A-Za-z']+\"")]),
        ("prints K+1 lines", [("[:k]", "[:k + 1]")]),
        ("non-ASCII letters count", [('r"[A-Za-z]+"', 'r"[^\\W\\d_]+"')]),
    ],
    "02-brackets": [
        ("reports innermost unclosed", [("stack[0][1]} unclosed {stack[0][0]}", "stack[-1][1]} unclosed {stack[-1][0]}")]),
        ("no escapes in strings", [("esc = True", "esc = False")]),
        ("unterminated string not detected", [('if in_str:\n        return f"ERR {str_col}', 'if False:\n        return f"ERR {str_col}')]),
        ("unclosed checked before unterminated", [(
            'if in_str:\n        return f"ERR {str_col} unterminated string"\n    if stack:\n        return f"ERR {stack[0][1]} unclosed {stack[0][0]}"',
            'if stack:\n        return f"ERR {stack[0][1]} unclosed {stack[0][0]}"\n    if in_str:\n        return f"ERR {str_col} unterminated string"',
        )]),
        ("0-based columns", [("enumerate(line, 1)", "enumerate(line)")]),
        ("strings not skipped", [("if ch == '\"':\n            in_str, str_col", "if False:\n            in_str, str_col")]),
        ("trailing newline makes an extra line", [('if lines and lines[-1] == "":\n        lines.pop()', "pass")]),
        ("backslash escapes outside strings too", [(
            "        if ch == '\"':\n            in_str, str_col = True, col",
            "        if ch == '\\\\':\n            in_str, esc, str_col = True, True, col\n            continue\n        if ch == '\"':\n            in_str, str_col = True, col",
        )]),
    ],
    "03-expr-eval": [
        ("floor division / Python modulo", [("q = abs(x) // abs(y)\n    if (x < 0) != (y < 0):", "q = x // y\n    if False:")]),
        ("right-associative + and -", [("node = (self.take(), node, self.term())", "node = (self.take(), node, self.expr())")]),
        ("right-associative * / %", [("node = (self.take(), node, self.unary())", "node = (self.take(), node, self.term())")]),
        ("trailing tokens ignored", [("if p.i != len(toks):\n            raise SyntaxErr", "if False:\n            raise SyntaxErr")]),
        ("unary plus accepted", [('if self.peek() == "-":\n            self.take()\n            return ("neg", self.unary())',
                                  'if self.peek() == "+":\n            self.take()\n            return self.unary()\n        if self.peek() == "-":\n            self.take()\n            return ("neg", self.unary())')]),
        ("division by zero reported before syntax", [(
            "    except SyntaxErr:\n        return \"ERROR syntax\"",
            "    except SyntaxErr:\n        return \"ERROR division by zero\" if \"/ 0\" in line or \"/0\" in line else \"ERROR syntax\"",
        )]),
        ("short-circuit: first zero divisor only checked left to right, right side skipped", [(
            "    if y == 0:\n        return 0, True",
            "    if y == 0 and not za:\n        return 0, True\n    if y == 0:\n        return 0, False",
        )]),
        ("tabs not allowed", [('if c in " \\t":', 'if c == " ":')]),
        ("64-bit wraparound on result", [('return "ERROR division by zero" if z else str(v)', 'return "ERROR division by zero" if z else str((v + 2**31) % 2**32 - 2**31)')]),
    ],
    "04-grid-paths": [
        ("no modulo", [("ways[u] = (ways[u] + ways[v]) % MOD", "ways[u] = ways[u] + ways[v]")]),
        ("64-bit wraparound", [("ways[u] = (ways[u] + ways[v]) % MOD", "ways[u] = (ways[u] + ways[v]) % (1 << 64)")]),
        ("ways overwritten, not summed", [("ways[u] = (ways[u] + ways[v]) % MOD", "ways[u] = ways[v]")]),
        ("unreachable prints -1 -1", [('return "-1 0\\n"', 'return "-1 -1\\n"')]),
        ("walls ignored at the border row", [('if flat[u] == "#":', 'if flat[u] == "#" and nr != h - 1:')]),
    ],
    "05-lru-cache": [
        ("GET does not refresh", [("cache.move_to_end(k)\n                out.append", "out.append")]),
        ("PUT update does not refresh", [("cache[k] = v\n                cache.move_to_end(k)", "cache[k] = v")]),
        ("STATE least recent first", [("reversed(cache)", "cache")]),
        ("capacity off by one", [("len(cache) >= cap", "len(cache) > cap")]),
        ("evicts most recent", [("cache.popitem(last=False)", "cache.popitem(last=True)")]),
        ("32-bit values", [("k, v = int(parts[1]), int(parts[2])", "k, v = int(parts[1]), (int(parts[2]) + 2**31) % 2**32 - 2**31")]),
    ],
    "06-intervals": [
        ("touching intervals not merged", [("l <= merged[-1][1]", "l < merged[-1][1]")]),
        ("merge takes r instead of max", [("max(merged[-1][1], r)", "r")]),
        ("32-bit total", [("str(sum(r - l for l, r in merged))", "str((sum(r - l for l, r in merged) + 2**31) % 2**32 - 2**31)")]),
        ("count line missing", [("out = [str(len(merged))]", "out = []")]),
    ],
    "07-bank-ledger": [
        ("accounts checked before amount", [(
            '    amt = cents(parts[-1])\n    if amt is None:\n        return "ERR invalid amount"\n    names = parts[1:-1]\n    if any(n not in acc for n in names):\n        return "ERR no such account"',
            '    names = parts[1:-1]\n    if any(n not in acc for n in names):\n        return "ERR no such account"\n    amt = cents(parts[-1])\n    if amt is None:\n        return "ERR invalid amount"',
        )]),
        ("funds checked before same-account", [(
            '    if cmd == "TRANSFER" and names[0] == names[1]:\n        return "ERR same account"\n    if acc[names[0]] < amt:\n        return "ERR insufficient funds"',
            '    if acc[names[0]] < amt:\n        return "ERR insufficient funds"\n    if cmd == "TRANSFER" and names[0] == names[1]:\n        return "ERR same account"',
        )]),
        ("float money", [('c = int(whole) * 100 + int((frac + "00")[:2])', "c = int(float(tok) * 100)")]),
        ("zero amount allowed", [("return c if c > 0 else None", "return c")]),
        ("leading zeros rejected", [('r"[0-9]{1,15}(\\.[0-9]{1,2})?"', 'r"(0|[1-9][0-9]{0,14})(\\.[0-9]{1,2})?"')]),
        ("blank lines print an error", [("if parts:\n            out.append(run(parts, acc))", 'out.append(run(parts, acc) if parts else "ERR bad command")')]),
        ("commands case-insensitive", [("cmd = parts[0]", "cmd = parts[0].upper()")]),
        ("names sorted case-insensitively", [("key=lambda s: s.encode()", "key=lambda s: (s.lower(), s)")]),
        ("16+ digit amounts accepted", [("{1,15}", "{1,18}")]),
        ("one decimal printed", [('{c % 100:02d}', '{c % 100}')]),
    ],
    "08-csv-stats": [
        ('"" kept as two quotes', [("buf.append('\"')\n                        i += 2", "buf.append('\"\"')\n                        i += 2")]),
        ("+5 counts as integer", [('INT = re.compile(r"-?[0-9]+")', 'INT = re.compile(r"[-+]?[0-9]+")')]),
        ("1.0 counts as integer", [('INT = re.compile(r"-?[0-9]+")', 'INT = re.compile(r"-?[0-9]+(\\.0+)?")')]),
        ("newline not counted in maxlen", [("max(len(v) for v in vals)", "max(len(v.replace(chr(10), '')) for v in vals)")]),
        ("empty values counted", [('if row[c] != ""', "if True")]),
        ("quoted empty counts as non-empty", [("value = \"\".join(buf)", "value = \"\".join(buf) or '\"\"'")]),
        ("trailing comma at EOF loses a field", [('            if i == n:  # trailing comma at EOF: one more empty field\n                rec.append("")', "            pass")]),
        ("header quotes not stripped", [("header, rows = records[0], records[1:]", "header, rows = [h if ',' not in h else '\"' + h + '\"' for h in records[0]], records[1:]")]),
    ],
    "09-topo-order": [
        ("FIFO queue instead of min-heap", [("v = heapq.heappop(heap)", "v = heap.pop(0)"), ("heapq.heappush(heap, u)", "heap.append(u)")]),
        ("self-loops ignored", [("adj[a].append(b)\n        indeg[b] += 1", "if a != b:\n            adj[a].append(b)\n            indeg[b] += 1")]),
        ("cycle prints partial order", [('return "CYCLE\\n"', 'return " ".join(map(str, order)) + "\\n"')]),
        ("max-heap", [("heap = [v for v in range(1, n + 1) if indeg[v] == 0]", "heap = [-v for v in range(1, n + 1) if indeg[v] == 0]"),
                      ("v = heapq.heappop(heap)", "v = -heapq.heappop(heap)"), ("heapq.heappush(heap, u)", "heapq.heappush(heap, -u)")]),
    ],
    "10-big-multiply": [
        ("prints -0", [('return f"{int(a) * int(b)}\\n"', 'return ("-" if (a[0] == "-") != (b[0] == "-") else "") + f"{abs(int(a) * int(b))}\\n"')]),
        ("64-bit wraparound", [('return f"{int(a) * int(b)}\\n"', 'return f"{(int(a) * int(b) + 2**63) % 2**64 - 2**63}\\n"')]),
        ("sign ignored", [('return f"{int(a) * int(b)}\\n"', 'return f"{abs(int(a) * int(b))}\\n"')]),
        ("double precision", [('return f"{int(a) * int(b)}\\n"', 'return f"{int(float(a) * float(b)) if len(a) + len(b) < 600 else int(a) * int(b)}\\n"')]),
    ],
}

# (task, mutant) pairs that cannot be killed because the statement rules out the inputs that differ
EXPECTED_SURVIVORS = {("01-word-freq", "non-ASCII letters count")}  # input is ASCII-only


MUTANT_TIMEOUT = 120  # seconds per mutant over all tests


def _mutant_worker(code: str, label: str, tests, out) -> None:
    mod = types.ModuleType("mutant")
    exec(compile(code, label, "exec"), mod.__dict__)
    for inp, exp, tname in tests:
        try:
            got = mod.solve(inp)
        except BaseException as e:  # a crash also kills the mutant
            out.put(f"{tname} ({type(e).__name__})")
            return
        if normalize(got) != normalize(exp):
            out.put(tname)
            return
    out.put(None)


def _run_mutant(code: str, label: str, tests) -> str | None:
    """Name of the first test that kills the mutant, or None if it survives.

    Runs in a child process: a mutant that loops forever (or far too long) would time
    out in a real run, so a timeout counts as killed.
    """
    ctx = multiprocessing.get_context("fork")
    out = ctx.Queue()
    p = ctx.Process(target=_mutant_worker, args=(code, label, tests, out))
    p.start()
    p.join(MUTANT_TIMEOUT)
    if p.is_alive():
        p.kill()
        p.join()
        return f"timeout after {MUTANT_TIMEOUT}s"
    try:
        return out.get(timeout=10)  # Queue.empty() is unreliable right after the child exits
    except Exception:
        return f"crash (exit {p.exitcode})"


def _task_mutants(task_id: str) -> tuple[list, set]:
    path = TASKS_DIR / task_id / "mutants.py"
    if not path.exists():
        return MUTANTS.get(task_id, []), {n for t, n in EXPECTED_SURVIVORS if t == task_id}
    ns: dict = {}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), ns)
    return ns["MUTANTS"], set(ns.get("EXPECTED_SURVIVORS", set()))


def check_task(task_id: str) -> list[str]:
    tdir = TASKS_DIR / task_id
    src = (tdir / "reference.py").read_text(encoding="utf-8")
    tests = sorted(
        ((p.read_text(encoding="utf-8"), p.with_suffix(".out").read_text(encoding="utf-8"), p.name)
         for p in (tdir / "tests").glob("*.in")),
        key=lambda t: len(t[0]),
    )
    survivors = []
    mutants, expected_survivors = _task_mutants(task_id)
    if not mutants:
        print(f"  (no mutants defined for {task_id})")
    for name, edits in mutants:
        code = src
        for old, new in edits:
            if code.count(old) != 1:
                raise SystemExit(f"{task_id} / {name}: pattern found {code.count(old)} times: {old!r}")
            code = code.replace(old, new)
        killer = _run_mutant(code, f"{task_id}:{name}", tests)
        expected = name in expected_survivors
        if killer:
            print(f"  killed   {name:<55} by {killer}" + ("  <-- expected to survive!" if expected else ""))
        else:
            print(f"  SURVIVED {name}" + ("  (equivalent mutant, expected)" if expected else ""))
            if not expected:
                survivors.append(f"{task_id}: {name}")
    return survivors


def main() -> int:
    ids = sys.argv[1:] or sorted(p.name for p in TASKS_DIR.iterdir() if (p / "task.md").exists())
    survivors = []
    for tid in ids:
        print(tid)
        survivors += check_task(tid)
    print()
    print("all mutants killed" if not survivors else "SURVIVORS:\n  " + "\n  ".join(survivors))
    return 1 if survivors else 0


if __name__ == "__main__":
    raise SystemExit(main())
