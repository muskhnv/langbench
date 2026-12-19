"""Task loading and test generation.

A task is a directory under tasks/:
    task.md       frontmatter (title, tags, time_limit) + statement shown to the model
    reference.py  Python reference: `solve(input: str) -> str`, also runnable as a program
    gen.py        `cases() -> list[str]`: deterministic test inputs
    tests/        NN.in / NN.out, produced by `langbench build-tests`
    solutions/    optional known-good solutions in other languages (used by the mock model)
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "tasks"


@dataclass
class TestCase:
    name: str
    input: str
    expected: str


def read_tests(tdir: Path) -> list[TestCase]:
    # numeric order: 100.in runs after 99.in
    ins = sorted(tdir.glob("*.in"), key=lambda p: (int(p.stem) if p.stem.isdigit() else 10**9, p.stem))
    return [
        TestCase(p.stem, p.read_text(encoding="utf-8"), p.with_suffix(".out").read_text(encoding="utf-8")) for p in ins
    ]


@dataclass
class Task:
    id: str
    title: str
    tags: list[str]
    statement: str
    dir: Path
    time_limit: float = 5.0
    _tests: list[TestCase] | None = field(default=None, repr=False)

    def tests(self) -> list[TestCase]:
        if self._tests is None:
            self._tests = read_tests(self.dir / "tests")
            if not self._tests:
                self._tests = None
                raise SystemExit(f"task {self.id}: no tests, run `langbench build-tests` first")
        return self._tests

    def examples(self) -> list[tuple[str, str]]:
        """Example input/output pairs embedded in the statement."""
        ins = re.findall(r"### Example input\s*```text\n(.*?)```", self.statement, re.S)
        outs = re.findall(r"### Example output\s*```text\n(.*?)```", self.statement, re.S)
        return list(zip(ins, outs))

    def fingerprint(self) -> str:
        """Hash of the statement, reference, generator and tests: results are only comparable if it matches."""
        h = hashlib.sha256()
        files = [self.dir / "task.md", self.dir / "reference.py", self.dir / "gen.py", *sorted((self.dir / "tests").glob("*"))]
        for p in files:
            if p.is_file():
                h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
        return h.hexdigest()[:16]

    def solution(self, ext: str) -> Path | None:
        p = self.dir / "solutions" / f"main{ext}"
        return p if p.exists() else None


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return meta, text[m.end():].strip() + "\n"


def load(task_dir: Path) -> Task:
    meta, body = _parse_frontmatter((task_dir / "task.md").read_text(encoding="utf-8"))
    return Task(
        id=task_dir.name,
        title=meta.get("title", task_dir.name),
        tags=[t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
        statement=body,
        dir=task_dir,
        time_limit=float(meta.get("time_limit", 5)),
    )


def load_all(selector: str = "all") -> list[Task]:
    dirs = sorted(p for p in TASKS_DIR.iterdir() if (p / "task.md").exists())
    tasks = [load(d) for d in dirs]
    if selector == "all":
        return tasks
    wanted = {s.strip() for s in selector.split(",")}
    picked = [t for t in tasks if t.id in wanted or any(tag in wanted for tag in t.tags)]
    if not picked:
        raise SystemExit(f"no tasks match {selector!r}")
    return picked


def _import(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def normalize(output: str) -> str:
    """Ignore trailing whitespace on lines and trailing blank lines."""
    lines = [ln.rstrip() for ln in output.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def build_tests(task: Task) -> int:
    """Run the reference over gen.cases() and write tests/. Also checks the statement's examples."""
    ref = _import(task.dir / "reference.py", f"ref_{task.id.replace('-', '_')}")
    gen = _import(task.dir / "gen.py", f"gen_{task.id.replace('-', '_')}")
    for i, (inp, out) in enumerate(task.examples(), 1):
        got = ref.solve(inp)
        if normalize(got) != normalize(out):
            raise SystemExit(
                f"task {task.id}: example {i} in task.md disagrees with reference\n"
                f"--- statement says:\n{out}\n--- reference gives:\n{got}"
            )
    cases = [inp for inp, _ in task.examples()] + list(gen.cases())
    tdir = task.dir / "tests"
    if tdir.exists():
        shutil.rmtree(tdir)
    tdir.mkdir()
    width = max(2, len(str(len(cases) - 1)))
    for i, inp in enumerate(cases):
        (tdir / f"{i:0{width}d}.in").write_text(inp, encoding="utf-8")
        (tdir / f"{i:0{width}d}.out").write_text(ref.solve(inp), encoding="utf-8")
    return len(cases)
