from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from langbench import languages, report, runner, tasks
from langbench.executors import make_executor
from langbench.models import make_model


def cmd_doctor(a: argparse.Namespace) -> int:
    with make_executor(a.docker, Path(a.out), a.docker_memory) as ex:
        for lang in languages.LANGUAGES.values():
            status = ex.version(lang) if ex.available(lang) else f"missing (`{lang.tool}` not found)"
            print(f"{lang.name:<7} {status}")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    for t in tasks.load_all():
        n = len(list((t.dir / "tests").glob("*.in"))) if (t.dir / "tests").exists() else 0
        print(f"{t.id:<18} {t.title:<28} tests={n:<3} tags={', '.join(t.tags)}")
    return 0


def cmd_build_tests(a: argparse.Namespace) -> int:
    for t in tasks.load_all(a.tasks):
        n = tasks.build_tests(t)
        print(f"{t.id:<18} {n} tests")
    return 0


def _references(args: list[str]) -> dict[str, str]:
    out = {}
    for arg in args:
        lang, sep, path = arg.partition("=")
        if not sep or lang in out:
            raise SystemExit(f"--notes takes LANG=FILE, once per language: {arg!r}")
        out[lang] = Path(path).read_text(encoding="utf-8")
    return out


def cmd_run(a: argparse.Namespace) -> int:
    if a.resume:
        # Everything except --jobs comes from the original run, so the resumed samples are comparable.
        resume_dir = Path(a.resume)
        cfg = json.loads((resume_dir / "config.json").read_text(encoding="utf-8"))
        specs = cfg["model_specs"]
        models = [make_model(s["spec"], s["effort"]) for s in specs]
        task_sel, lang_sel = ",".join(cfg["tasks"]), ",".join(cfg["languages"])
        samples, max_attempts = cfg["samples"], cfg["max_attempts"]
        references = cfg.get("language_references", {})
    else:
        if not a.model:
            raise SystemExit("--model is required (or --resume RUN_DIR)")
        if a.samples < 1 or a.max_attempts < 1:
            raise SystemExit("--samples and --max-attempts must be at least 1")
        resume_dir = None
        names = [m.strip() for m in a.model.split(",") if m.strip()]
        if len(set(names)) != len(names):
            raise SystemExit("a model is listed twice in --model")
        specs = [{"spec": m, "effort": a.effort} for m in names]
        models = [make_model(s["spec"], s["effort"]) for s in specs]
        task_sel, lang_sel, samples, max_attempts = a.tasks, a.lang, a.samples, a.max_attempts
        references = _references(a.notes)
    if a.jobs < 1:
        raise SystemExit("--jobs must be at least 1")
    out, problem = runner.run(
        tasks=tasks.load_all(task_sel),
        langs=languages.with_references(languages.get(lang_sel), references),
        models=models,
        samples=samples,
        max_attempts=max_attempts,
        jobs=a.jobs,
        out_root=Path(a.out),
        label=a.label,
        resume_dir=resume_dir,
        model_specs=specs,
        docker_image=a.docker,
        docker_memory=a.docker_memory,
    )
    print(report.write(out))
    if problem:
        print(problem, file=sys.stderr)
        return 1
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    print(report.write(Path(a.run_dir)))
    return 0


def _docker_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--docker", metavar="IMAGE", default=None,
                   help="build and run code in this toolchain image (see docker/Dockerfile) instead of locally")
    p.add_argument("--docker-memory", default="8g", help="memory limit for the container (all parallel jobs share it)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="langbench", description="Which programming language do LLMs write best?")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="show which toolchains are available")
    _docker_args(d)
    d.add_argument("--out", default=str(tasks.ROOT / "results"))
    d.set_defaults(fn=cmd_doctor)
    sub.add_parser("list", help="list tasks").set_defaults(fn=cmd_list)

    b = sub.add_parser("build-tests", help="generate tests/ from gen.py + reference.py")
    b.add_argument("--tasks", default="all", help="task ids or tags, comma-separated")
    b.set_defaults(fn=cmd_build_tests)

    r = sub.add_parser("run", help="run the benchmark")
    r.add_argument("--model", help="comma-separated, e.g. claude-opus-5-5,claude-sonnet-5-5 or mock")
    r.add_argument("--lang", default="all", help="comma-separated: " + ",".join(languages.LANGUAGES))
    r.add_argument("--tasks", default="all", help="task ids or tags, comma-separated")
    r.add_argument("--samples", type=int, default=3, help="independent samples per (task, lang, model)")
    r.add_argument("--max-attempts", type=int, default=3, help="1 = no feedback; N = up to N-1 repair rounds")
    r.add_argument("--effort", default="high", help="Claude effort level (low|medium|high|xhigh|max), '' for model default")
    r.add_argument("--notes", action="append", default=[], metavar="LANG=FILE",
                   help="append a reference sheet to that language's system prompt (recorded in config.json)")
    r.add_argument("--jobs", type=int, default=4, help="samples running in parallel")
    r.add_argument("--out", default=str(tasks.ROOT / "results"))
    r.add_argument("--label", default=None, help="suffix for the run directory name")
    r.add_argument("--resume", default=None, metavar="RUN_DIR",
                   help="continue an interrupted run: skips finished samples, retries API errors")
    _docker_args(r)
    r.set_defaults(fn=cmd_run)

    rp = sub.add_parser("report", help="re-render the summary of a run")
    rp.add_argument("run_dir")
    rp.set_defaults(fn=cmd_report)

    a = p.parse_args(argv)
    if getattr(a, "effort", None) == "":
        a.effort = None
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
