"""The benchmark loop: prompt -> code -> build -> test -> feedback -> repeat."""

from __future__ import annotations

import itertools
import json
import os
import platform
import random
import re
import shutil
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from langbench import __version__, errors
from langbench.executors import make_executor
from langbench.languages import Language
from langbench.models import MAX_TOKENS, FatalModelError, RetryableModelError
from langbench.tasks import Task, normalize

COMPILE_TIMEOUT = 180.0
FEEDBACK_LIMIT = 4000
RETRY_DELAYS = (15, 30, 60, 120, 240, 480)  # ~16 minutes of backoff on rate limits / overload
NON_CODE_TAGS = {"text", "txt", "console", "output", "shell", "sh", "bash", "plaintext", "input", "markdown", "md"}

SYSTEM = """You are an expert {display} programmer taking part in a programming benchmark.
Write a complete, self-contained {display} program that solves the task.

Rules:
- Read all input from standard input and write the answer to standard output, exactly in the specified format. Print nothing else to stdout.
- Exit with status 0.
- Use only the standard library.
- Toolchain: {version}. The program is a single file `{src}`, built and run with: `{build}`.
{notes}
- Reply with exactly one fenced code block (```{fence}) that contains the whole file."""


@dataclass
class Job:
    task: Task
    lang: Language
    model: object
    sample: int


def system_prompt(lang: Language, version: str) -> str:
    prompt = SYSTEM.format(
        display=lang.display,
        version=version,
        src=lang.src,
        build=lang.build_cmd_str(),
        notes=lang.notes,
        fence=lang.fences[0],
    ).replace("\n\n-", "\n-")
    if lang.reference:
        prompt += f"\n\nReference for {version}:\n\n{lang.reference.strip()}\n"
    return prompt


def user_prompt(task: Task) -> str:
    return f"# {task.title}\n\n{task.statement}"


# --- code extraction -------------------------------------------------------

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`]*)[^`\n]*$")


def code_blocks(text: str) -> list[tuple[str, str, bool]]:
    """Markdown fenced blocks as (info tag, body, closed).

    Fences must start a line (CommonMark), so a ``` inside a Rust doc comment
    or a string literal does not end the block.
    """
    lines = text.split("\n")
    blocks, i = [], 0
    while i < len(lines):
        m = _FENCE.match(lines[i])
        if not m:
            i += 1
            continue
        fence, tag = m.group(1), m.group(2).lower()
        body, j, closed = [], i + 1, False
        while j < len(lines):
            s = lines[j].strip()
            if len(s) >= len(fence) and set(s) == {fence[0]} and len(lines[j]) - len(lines[j].lstrip(" ")) <= 3:
                closed = True
                break
            body.append(lines[j])
            j += 1
        blocks.append((tag, "\n".join(body) + "\n", closed))
        i = j + 1
    return blocks


def extract_code(text: str, lang: Language) -> str | None:
    """The program: the longest complete block tagged with the language, else the longest untagged one."""
    blocks = [(tag, body) for tag, body, closed in code_blocks(text) if closed and body.strip()]
    tagged = [b for t, b in blocks if t in lang.fences]
    if tagged:
        return max(tagged, key=len)
    untagged = [b for t, b in blocks if t == ""]
    if untagged:
        return max(untagged, key=len)
    return None


# --- helpers -----------------------------------------------------------------

def _clip(s: str, n: int = FEEDBACK_LIMIT) -> str:
    if len(s) <= n:
        return s
    return s[:n] + f"\n... [{len(s) - n} more characters truncated]"


def _clip_block(s: str, n: int = 1500) -> str:
    return _clip(s, n) if s else "(empty)"


_HOME = os.path.expanduser("~")
_USER = os.environ.get("USER", "")


def scrub(text: str, adir: Path) -> str:
    """Remove local paths and the user name from anything sent back to the model or stored as an error."""
    for p in {str(adir.resolve()), str(adir)}:
        text = text.replace(p + os.sep, "").replace(p, ".")
    if _HOME and _HOME != "/":
        text = text.replace(_HOME, "~")
    if len(_USER) >= 3:
        text = re.sub(rf"(?<![\w.-]){re.escape(_USER)}(?![\w-])", "user", text)
    return text


class Recorder:
    def __init__(self, out: Path):
        self.out = out
        self.lock = threading.Lock()
        out.mkdir(parents=True, exist_ok=True)

    def write(self, name: str, row: dict) -> None:
        with self.lock, open(self.out / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


class Stopped(Exception):
    """Run is shutting down; the sample is left unrecorded so --resume runs it again."""


def _generate(model, system: str, messages: list[dict], task: Task, lang: Language, stop: threading.Event):
    for i, delay in enumerate((*RETRY_DELAYS, None)):
        if stop.is_set():
            raise Stopped
        try:
            return model.generate(system, messages, task=task, lang=lang)
        except RetryableModelError:
            if delay is None:
                raise
            jittered = delay * random.uniform(0.8, 1.2)
            print(f"  provider busy, retrying in {jittered:.0f}s ({task.id}/{lang.name})", file=sys.stderr)
            end = time.monotonic() + jittered
            while time.monotonic() < end:
                if stop.is_set():
                    raise Stopped
                time.sleep(0.5)
    raise AssertionError("unreachable")


# --- one sample --------------------------------------------------------------

def _test(task: Task, lang: Language, adir: Path, ex) -> dict:
    """Run all tests, stop at the first failure. Returns a result dict incl. feedback."""
    tests = task.tests()
    # Warm-up run (output ignored): the first launch of a new binary pays one-off OS costs (e.g. code signing on macOS).
    ex.run(lang.run, adir, "", timeout=2.0, env=lang.env)
    max_cpu = 0.0
    for idx, tc in enumerate(tests):
        res = ex.run(lang.run, adir, tc.input, timeout=task.time_limit, env=lang.env)
        if res.timed_out:
            # One retry: a single timeout can be machine noise (parallel jobs, efficiency cores in a VM).
            # Only a program that is too slow twice in a row counts as a timeout.
            res = ex.run(lang.run, adir, tc.input, timeout=task.time_limit, env=lang.env)
        max_cpu = max(max_cpu, res.cpu)
        common = {"failed_test": tc.name, "tests_passed": idx, "tests_total": len(tests), "max_cpu": round(max_cpu, 3)}
        if res.timed_out:
            return {
                "status": "timeout", "category": "timeout", **common,
                "feedback": (
                    f"Your program exceeded the time limit of {task.time_limit:g}s CPU time on this input:\n"
                    f"```\n{_clip_block(tc.input)}\n```\nMake it faster and reply with the complete corrected file."
                ),
            }
        if res.returncode != 0:
            cat = errors.classify_runtime(lang.name, res)
            stderr = scrub(res.stderr, adir)
            return {
                "status": "runtime_error", "category": cat, **common, "error": _clip(stderr, 300),
                "feedback": (
                    f"Your program crashed ({cat}, exit status {res.returncode}) on this input:\n"
                    f"```\n{_clip_block(tc.input)}\n```\nstderr:\n```\n{_clip_block(stderr)}\n```\n"
                    "Fix it and reply with the complete corrected file."
                ),
            }
        if normalize(res.stdout) != normalize(tc.expected):
            return {
                "status": "wrong_answer", "category": "wrong_answer", **common,
                "feedback": (
                    "Your program produced the wrong output.\n\nInput:\n"
                    f"```\n{_clip_block(tc.input)}\n```\nExpected output:\n```\n{_clip_block(tc.expected)}\n```\n"
                    f"Your output:\n```\n{_clip_block(res.stdout)}\n```\n"
                    "Fix it and reply with the complete corrected file."
                ),
            }
    return {"status": "pass", "category": None, "tests_passed": len(tests), "tests_total": len(tests),
            "max_cpu": round(max_cpu, 3)}


def run_job(job: Job, rec: Recorder, max_attempts: int, stop: threading.Event, ex) -> dict | None:
    task, lang, model = job.task, job.lang, job.model
    # exec_id ties attempt rows to the sample row, so a resumed run never mixes in rows of an interrupted try
    base = {"task": task.id, "lang": lang.name, "model": model.name, "sample": job.sample, "exec_id": uuid.uuid4().hex}
    work = rec.out / "code" / task.id / lang.name / model.name.replace("/", "_") / f"s{job.sample}"
    if stop.is_set():
        return None
    if work.exists():
        shutil.rmtree(work)  # leftovers of an interrupted or failed earlier try
    system = system_prompt(lang, ex.version(lang))
    messages: list[dict] = [{"role": "user", "content": user_prompt(task)}]
    tokens_in = tokens_out = 0
    final = "fail"
    attempt = 0
    try:
        for attempt in range(1, max_attempts + 1):
            t0 = time.monotonic()
            try:
                reply = _generate(model, system, messages, task, lang, stop)
            except RetryableModelError as e:
                rec.write("attempts.jsonl", {**base, "attempt": attempt, "status": "api_error", "error": str(e)[:500]})
                final = "api_error"  # excluded from scores; --resume runs the sample again
                break
            latency = time.monotonic() - t0
            tokens_in += reply.input_tokens
            tokens_out += reply.output_tokens
            row = {
                **base, "attempt": attempt, "stop_reason": reply.stop_reason,
                "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens, "latency": round(latency, 2),
            }
            if reply.stop_reason == "refusal":
                rec.write("attempts.jsonl", {**row, "status": "refusal", "category": reply.detail or None})
                final = "refusal"
                break
            messages.append({"role": "assistant", "content": reply.assistant_content or reply.text or "(empty reply)"})

            adir = work / f"a{attempt}"
            adir.mkdir(parents=True, exist_ok=True)
            (adir / "reply.md").write_text(reply.text, encoding="utf-8")

            if reply.stop_reason == "max_tokens":
                rec.write("attempts.jsonl", {**row, "status": "truncated", "category": "truncated"})
                messages.append({"role": "user", "content": (
                    "Your reply was cut off at the output limit before the program was complete. "
                    "Reply with only the complete program in one fenced code block."
                )})
                continue
            code = extract_code(reply.text, lang)
            if code is None:
                rec.write("attempts.jsonl", {**row, "status": "no_code", "category": "no_code"})
                messages.append({"role": "user", "content": (
                    f"I could not find a ```{lang.fences[0]} code block in your reply. "
                    "Reply with the complete program in one fenced code block."
                )})
                continue
            (adir / lang.src).write_text(code, encoding="utf-8")

            if lang.compile:
                build = ex.run(lang.compile, adir, timeout=COMPILE_TIMEOUT, env=lang.env, limit="wall")
                if not build.ok:
                    out = scrub((build.stderr + build.stdout).strip(), adir)
                    (adir / "build.log").write_text(out, encoding="utf-8")
                    cat, line = errors.classify_compile(lang.name, out)
                    if build.timed_out:
                        cat, line = "compile_timeout", "compiler timed out"
                    rec.write("attempts.jsonl", {**row, "status": "compile_error", "category": cat, "error": line[:300],
                                                 "compile_time": round(build.duration, 2)})
                    messages.append({"role": "user", "content": (
                        f"Your program failed to compile:\n```\n{_clip(out)}\n```\n"
                        "Fix it and reply with the complete corrected file in one code block."
                    )})
                    continue
                row["compile_time"] = round(build.duration, 2)

            result = _test(task, lang, adir, ex)
            feedback = result.pop("feedback", None)
            rec.write("attempts.jsonl", {**row, **result})
            for junk in ("prog", ".zig-cache", "__pycache__"):
                p = adir / junk
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                elif p.exists():
                    p.unlink()
            if result["status"] == "pass":
                final = "pass"
                break
            messages.append({"role": "user", "content": feedback})
    except Stopped:
        return None
    except FatalModelError:
        raise
    except Exception:  # a harness bug must not take down the whole run
        tb = traceback.format_exc()
        print(f"harness error in {task.id}/{lang.name}/{model.name}/s{job.sample}:\n{tb}", file=sys.stderr)
        rec.write("attempts.jsonl", {**base, "attempt": attempt, "status": "harness_error", "error": tb[-1000:]})
        final = "harness_error"

    summary = {
        **base, "result": final, "attempts": attempt, "first_try": final == "pass" and attempt == 1,
        "input_tokens": tokens_in, "output_tokens": tokens_out,
    }
    rec.write("samples.jsonl", summary)
    return summary


# --- whole run ---------------------------------------------------------------

def completed(run_dir: Path) -> set[tuple[str, str, str, int]]:
    """Samples of an earlier run that finished with a final result (API and harness errors run again)."""
    path = run_dir / "samples.jsonl"
    if not path.exists():
        return set()
    latest: dict[tuple, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            s = json.loads(line)
            latest[(s["model"], s["task"], s["lang"], s["sample"])] = s["result"]
    return {k for k, r in latest.items() if r in ("pass", "fail", "refusal")}


def _fresh_dir(out_root: Path, label: str | None) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = out_root / (f"{stamp}-{label}" if label else stamp)
    out, n = base, 2
    while out.exists():
        out, n = Path(f"{base}-{n}"), n + 1
    return out


def run(
    tasks: list[Task], langs: list[Language], models: list, samples: int,
    max_attempts: int, jobs: int, out_root: Path, label: str | None,
    resume_dir: Path | None = None, model_specs: list[dict] | None = None,
    docker_image: str | None = None, docker_memory: str = "8g",
) -> tuple[Path, str | None]:
    """Run the benchmark. Returns (run directory, problem message or None if the run completed)."""
    root = (resume_dir.parent if resume_dir is not None else out_root).resolve()
    with make_executor(docker_image, root, docker_memory) as ex:
        return _run(tasks, langs, models, samples, max_attempts, jobs, out_root, label, resume_dir, model_specs, ex)


def _run(tasks, langs, models, samples, max_attempts, jobs, out_root, label, resume_dir, model_specs, ex):
    ready = []
    for lang in langs:
        if ex.available(lang):
            ready.append(lang)
        else:
            print(f"skip {lang.name}: `{lang.tool}` not found", file=sys.stderr)
    if not ready:
        raise SystemExit("no languages available")
    for t in tasks:
        t.tests()  # fail early if tests are missing
    fingerprints = {t.id: t.fingerprint() for t in tasks}

    if resume_dir is not None:
        out = resume_dir
        rec = Recorder(out)
        old = json.loads((out / "config.json").read_text(encoding="utf-8"))
        for lang in ready:
            was = old["languages"].get(lang.name, {}).get("version")
            if was and was != ex.version(lang):
                raise SystemExit(f"cannot resume: {lang.name} is now {ex.version(lang)!r}, the run used {was!r}")
        if old.get("executor", {}).get("kind", "local") != ex.kind:
            raise SystemExit(f"cannot resume: the run used the {old['executor']['kind']} executor; pass the same --docker setting")
        changed = [t for t, fp in fingerprints.items() if old.get("task_fingerprints", {}).get(t, fp) != fp]
        if changed:
            raise SystemExit(f"cannot resume: tasks or tests changed since the run started: {', '.join(changed)}")
        skip = completed(out)
    else:
        out = _fresh_dir(out_root, label)
        rec = Recorder(out)
        config = {
            "created": out.name, "harness_version": __version__,
            "models": [m.name for m in models], "model_specs": model_specs or [],
            "thinking": "model default (adaptive on current Claude models)",
            "max_tokens_per_reply": MAX_TOKENS,
            "samples": samples, "max_attempts": max_attempts, "jobs": jobs,
            "tasks": [t.id for t in tasks],
            "task_fingerprints": fingerprints,
            "time_limits_cpu_seconds": {t.id: t.time_limit for t in tasks},
            "host": {"os": platform.platform(), "machine": platform.machine(), "cpus": os.cpu_count(),
                     "python": platform.python_version()},
            "executor": ex.describe(),
            "languages": {lang.name: {"version": ex.version(lang), "build": lang.build_cmd_str()} for lang in ready},
            "language_references": {lang.name: lang.reference for lang in ready if lang.reference},
            "system_prompts": {lang.name: system_prompt(lang, ex.version(lang)) for lang in ready},
        }
        (out / "config.json").write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
        skip = set()

    job_list = [
        Job(t, lang, m, s)
        for m, t, lang, s in itertools.product(models, tasks, ready, range(samples))
        if (m.name, t.id, lang.name, s) not in skip
    ]
    # Interleave models/languages so provider load and machine load don't line up with one of them.
    random.Random(0).shuffle(job_list)
    print(f"{len(job_list)} samples to run ({len(skip)} already done) -> {out}", file=sys.stderr)

    stop = threading.Event()
    problem = None
    done = 0
    pool = ThreadPoolExecutor(max_workers=jobs)
    futures = [pool.submit(run_job, j, rec, max_attempts, stop, ex) for j in job_list]
    try:
        for fut in as_completed(futures):
            try:
                r = fut.result()
            except FatalModelError as e:
                problem = f"stopped: the model API rejected a request ({e}). Fix the cause, then --resume."
                stop.set()
                break
            if r is None:
                continue
            done += 1
            mark = {"pass": "✓", "fail": "✗"}.get(r["result"], "!")
            print(
                f"[{done}/{len(job_list)}] {mark} {r['task']:<16} {r['lang']:<6} {r['model']} "
                f"s{r['sample']} rounds={r['attempts']}" + ("" if mark != "!" else f" ({r['result']})"),
                file=sys.stderr,
            )
    except KeyboardInterrupt:
        problem = "interrupted"
        stop.set()
        print("\ninterrupted: waiting for in-flight steps to finish (Ctrl-C again to force)...", file=sys.stderr)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    if problem:
        problem += f"\ncontinue with: langbench run --resume {out}"
    return out, problem
