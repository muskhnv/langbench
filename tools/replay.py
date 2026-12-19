"""Rebuild and retest the code of a finished run in another toolchain image. No model calls.

    python tools/replay.py results/<run> --lang zig --docker langbench-toolchains:2026.12-zig0.15.2

Uses each sample's first attempt. Replies that were cut off at the token limit have no code and count
as failures, as in the original run.

If a task's tests changed after the run, the ones it used are taken from results/archived-tests/<task>/<fingerprint>/.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from langbench import errors, languages, report, runner, tasks  # noqa: E402
from langbench.executors import make_executor  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run_dir", type=Path)
    p.add_argument("--lang", required=True)
    p.add_argument("--docker", required=True, metavar="IMAGE")
    p.add_argument("--tasks", default="all", help="task ids or tags, comma-separated")
    p.add_argument("--current-tests", action="store_true", help="judge on today's tests even if they changed")
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()

    lang = languages.get(a.lang)[0]
    config, samples, attempts = report.load_run(a.run_dir)
    by_id = {t.id: t for t in tasks.load_all(a.tasks)}
    for t, fp in config["task_fingerprints"].items():
        if t in by_id and by_id[t].fingerprint() != fp and not a.current_tests:
            archive = ROOT / "results" / "archived-tests" / t / fp
            if not archive.exists():
                raise SystemExit(f"task {t} changed since the run; replay would not be comparable")
            by_id[t]._tests = tasks.read_tests(archive)
    original = {r["exec_id"]: r["status"] for r in attempts if r["attempt"] == 1}
    todo = [s for s in samples if s["lang"] == lang.name and s["task"] in by_id]

    scratch = ROOT / "results"
    scratch.mkdir(exist_ok=True)
    with make_executor(a.docker, scratch) as ex, tempfile.TemporaryDirectory(dir=scratch, prefix="replay-") as tmp:
        version = ex.version(lang)

        def one(s: dict) -> tuple[dict, str, str]:
            src = (a.run_dir / "code" / s["task"] / lang.name / s["model"].replace("/", "_")
                   / f"s{s['sample']}" / "a1" / lang.src)
            if not src.exists():
                return s, "no_code", ""
            d = Path(tempfile.mkdtemp(dir=tmp))
            (d / lang.src).write_bytes(src.read_bytes())
            if lang.compile:
                b = ex.run(lang.compile, d, timeout=runner.COMPILE_TIMEOUT, env=lang.env, limit="wall")
                if not b.ok:
                    out = runner.scrub((b.stderr + b.stdout).strip(), d)
                    return s, "compile_error", errors.classify_compile(lang.name, out)[1]
            return s, runner._test(by_id[s["task"]], lang, d, ex)["status"], ""

        with ThreadPoolExecutor(a.jobs) as pool:
            results = list(pool.map(one, todo))

    print(f"{version}, code written for {config['languages'][lang.name]['version']}")
    before, after, errs = defaultdict(Counter), defaultdict(Counter), Counter()
    for s, status, err in results:
        before[s["model"]][original[s["exec_id"]]] += 1
        after[s["model"]][status] += 1
        if err:
            errs[err.split("error: ")[-1][:100]] += 1
    for m in sorted(after):
        n = sum(after[m].values())
        print(f"{m}: first attempts passing {before[m]['pass']}/{n} -> {after[m]['pass']}/{n}   {dict(after[m])}")
    for e, n in errs.most_common(6):
        print(f"  {n:>3}  {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
