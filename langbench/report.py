"""Aggregate a run directory into tables (markdown + JSON)."""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from langbench import errors

SCORED = ("pass", "fail")


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def _pct_ci(k: int, n: int) -> str:
    if not n:
        return "–"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.0f}% ({100 * lo:.0f}–{100 * hi:.0f})"


def _pct(k: int, n: int) -> str:
    return f"{100 * k / n:.0f}%" if n else "–"


def _table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def load_run(run_dir: Path) -> tuple[dict, list[dict], list[dict]]:
    """Config, final sample rows, and the attempt rows that belong to them.

    A resumed run may contain several executions of the same sample; only the
    last one counts, and only attempt rows with its exec_id are used.
    """
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    latest: dict[tuple, dict] = {}
    for s in _load(run_dir / "samples.jsonl"):
        latest[(s["model"], s["task"], s["lang"], s["sample"])] = s
    samples = list(latest.values())
    keep = {s.get("exec_id") for s in samples}
    attempts = [a for a in _load(run_dir / "attempts.jsonl") if a.get("exec_id") in keep]
    return config, samples, attempts


def summarize(run_dir: Path) -> tuple[str, dict]:
    config, samples, attempts = load_run(run_dir)
    k = config["max_attempts"]

    scored = [s for s in samples if s["result"] in SCORED]
    excluded = Counter(s["result"] for s in samples if s["result"] not in SCORED)
    excluded_ml = Counter((s["model"], s["lang"]) for s in samples if s["result"] not in SCORED)

    first_attempt = {
        (a["model"], a["lang"], a["task"], a["sample"]): a["status"] for a in attempts if a.get("attempt") == 1
    }

    by_ml: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for s in scored:
        by_ml[(s["model"], s["lang"])].append(s)

    def order(item):
        (model, _), ss = item
        return model, -sum(s["result"] == "pass" for s in ss) / len(ss), -sum(s["first_try"] for s in ss) / len(ss)

    main_rows, data = [], {"overall": [], "errors": {}, "tasks": {}}
    for (model, lang), ss in sorted(by_ml.items(), key=order):
        n = len(ss)
        first = sum(s["first_try"] for s in ss)
        solved = [s for s in ss if s["result"] == "pass"]
        avg_att = sum(s["attempts"] for s in solved) / len(solved) if solved else 0.0
        fa = Counter(first_attempt.get((model, lang, s["task"], s["sample"]), "missing") for s in ss)
        avg_out = sum(s["output_tokens"] for s in ss) / n
        lo1, hi1 = wilson(first, n)
        lok, hik = wilson(len(solved), n)
        data["overall"].append({
            "model": model, "lang": lang, "n": n,
            "pass@1": first / n, "pass@1_ci95": [lo1, hi1],
            f"solved@{k}": len(solved) / n, f"solved@{k}_ci95": [lok, hik],
            "avg_attempts_when_solved": avg_att, "first_attempt": dict(fa), "avg_output_tokens": avg_out,
            "excluded": excluded_ml[(model, lang)],
        })
        main_rows.append([
            model, lang, n, _pct_ci(first, n), _pct_ci(len(solved), n), f"{avg_att:.2f}" if solved else "–",
            _pct(fa["compile_error"], n), _pct(fa["runtime_error"] + fa["timeout"], n),
            _pct(fa["wrong_answer"], n), _pct(fa["no_code"] + fa["truncated"], n), f"{avg_out:.0f}",
            excluded_ml[(model, lang)] or "",
        ])

    # Failure categories over all attempts of scored samples, per language
    scored_ids = {s["exec_id"] for s in scored}
    err_by_lang: dict[str, Counter] = defaultdict(Counter)
    rt_by_lang: dict[str, Counter] = defaultdict(Counter)
    for a in attempts:
        if a.get("exec_id") not in scored_ids:
            continue
        if a.get("status") == "compile_error":
            cat = a.get("category") or "other"
            if a.get("error") and cat != "compile_timeout":
                # re-classify from the stored first error line, so classifier fixes apply to old runs too
                cat = errors.classify_compile(a["lang"], a["error"])[0]
            err_by_lang[a["lang"]][cat] += 1
        elif a.get("status") in ("runtime_error", "timeout"):
            rt_by_lang[a["lang"]][a.get("category") or "other"] += 1
    err_rows = []
    for lang in sorted(set(err_by_lang) | set(rt_by_lang)):
        ce, rt = err_by_lang[lang], rt_by_lang[lang]
        data["errors"][lang] = {"compile": dict(ce), "runtime": dict(rt)}
        err_rows.append([
            lang, sum(ce.values()), ", ".join(f"{c} {n}" for c, n in ce.most_common(5)) or "–",
            sum(rt.values()), ", ".join(f"{c} {n}" for c, n in rt.most_common(4)) or "–",
        ])

    # Per-task matrix: first try / solved / samples, per language (all models pooled)
    langs = sorted({s["lang"] for s in scored})
    cell: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    for s in scored:
        c = cell[(s["task"], s["lang"])]
        c[0] += s["first_try"]
        c[1] += s["result"] == "pass"
        c[2] += 1
    task_rows = []
    for task in config["tasks"]:
        row = [task]
        for lang in langs:
            f1, sv, n = cell.get((task, lang), [0, 0, 0])
            row.append(f"{f1}/{sv}/{n}" if n else "–")
            data["tasks"].setdefault(task, {})[lang] = {"first_try": f1, "solved": sv, "n": n}
        task_rows.append(row)

    md = [f"# Run {run_dir.name}", ""]
    md.append(f"Models: {', '.join(config['models'])} · samples per cell: {config['samples']} · max attempts: {k}")
    md.append("")
    md.append("Toolchains: " + "; ".join(f"{l}: {v['version']}" for l, v in config["languages"].items()))
    if excluded:
        md.append("")
        md.append("Excluded from scores: " + ", ".join(f"{n} {r}" for r, n in sorted(excluded.items()))
                  + ". Exclusions are not random (long, failing conversations hit API errors more often), so "
                  "finish them with `langbench run --resume` before publishing.")
    md += ["", "## Overall", "",
           "Percentages with 95% Wilson intervals. Samples of one task are correlated, so treat differences "
           "smaller than the intervals as noise. Python's build step only checks syntax, so its name and type "
           "errors show up as crashes, not compile errors.", "",
           _table(["model", "lang", "n", "pass@1", f"solved@{k}", "rounds (solved)",
                   "1st: compile err", "1st: crash/timeout", "1st: wrong", "1st: no/cut code", "out tokens",
                   "excluded"], main_rows)]
    md += ["", "## Why attempts failed (all rounds)", "",
           _table(["lang", "compile errors", "top categories", "crashes/timeouts", "top kinds"], err_rows)]
    md += ["", "## Per task (first try / solved / samples)", "", _table(["task", *langs], task_rows), ""]
    return "\n".join(md), data


def write(run_dir: Path) -> str:
    md, data = summarize(run_dir)
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (run_dir / "summary.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return md
