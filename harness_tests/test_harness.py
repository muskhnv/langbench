"""Regression tests for the harness itself (no network, no API key).

    python -m unittest discover harness_tests
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from langbench import errors, languages, report, runner, sandbox, tasks
from langbench.executors import DockerExecutor, LocalExecutor
from langbench.models import FatalModelError, Reply, RetryableModelError

PY = languages.LANGUAGES["python"]
RUST = languages.LANGUAGES["rust"]
INTERVALS = tasks.load(tasks.TASKS_DIR / "06-intervals")
REF = (INTERVALS.dir / "reference.py").read_text()


class ExtractCode(unittest.TestCase):
    def test_rust_doc_comment_with_fence(self):
        code = 'fn main() {}\n/// Example:\n/// ```\n/// let x = 1;\n/// ```\nfn f() {}\n'
        self.assertEqual(runner.extract_code(f"Here:\n```rust\n{code}```\n", RUST), code)

    def test_longest_tagged_block_wins_over_later_snippet(self):
        full = "import sys\n" + "x = 1\n" * 20
        text = f"```python\n{full}```\nThe key change is:\n```python\nx = 2\n```\n"
        self.assertEqual(runner.extract_code(text, PY), full)

    def test_truncated_block_is_not_compiled(self):
        text = "Example input:\n```text\n1 2\n```\n```python\nimport sys\nprint(sum("
        self.assertIsNone(runner.extract_code(text, PY))

    def test_text_blocks_are_never_code(self):
        self.assertIsNone(runner.extract_code("```text\n3\n1 2\n```\n", PY))

    def test_tilde_fences_and_python3_tag(self):
        self.assertEqual(runner.extract_code("~~~python3\nprint(1)\n~~~\n", PY), "print(1)\n")

    def test_untagged_block_is_accepted(self):
        self.assertEqual(runner.extract_code("```\nprint(1)\n```", PY), "print(1)\n")


class TestOrder(unittest.TestCase):
    def test_numeric_order_beyond_99(self):
        d = Path(tempfile.mkdtemp())
        (d / "tests").mkdir()
        for name in ("00", "09", "10", "99", "100", "101"):
            (d / "tests" / f"{name}.in").write_text(name)
            (d / "tests" / f"{name}.out").write_text(name)
        t = tasks.Task("x", "x", [], "", d)
        self.assertEqual([tc.name for tc in t.tests()], ["00", "09", "10", "99", "100", "101"])
        shutil.rmtree(d)


class Generators(unittest.TestCase):
    def test_same_tests_in_every_process(self):
        """String hashing is seeded per process, so a generator that iterates over a set gives different tests."""
        code = (
            "import hashlib\nfrom langbench import tasks\n"
            "for t in tasks.load_all():\n"
            "    cases = tasks._import(t.dir / 'gen.py', 'gen').cases()\n"
            "    print(t.id, hashlib.sha256(repr(cases).encode()).hexdigest())\n"
        )
        ps = [
            subprocess.Popen([sys.executable, "-c", code], cwd=tasks.ROOT, stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "PYTHONHASHSEED": seed})
            for seed in ("1", "2")
        ]
        a, b = (p.communicate()[0].splitlines() for p in ps)
        self.assertEqual(len(a), len(tasks.load_all()))
        self.assertEqual(a, b)


class Scrub(unittest.TestCase):
    def test_paths_and_home_removed(self):
        adir = Path(tempfile.mkdtemp())
        home = str(Path.home())
        text = f'File "{adir}/main.py", line 3\n{home}/x/y.zig:1:1'
        out = runner.scrub(text, adir)
        self.assertNotIn(str(adir), out)
        self.assertNotIn(home, out)
        self.assertIn('File "main.py", line 3', out)


class Classify(unittest.TestCase):
    def test_c_linker_error(self):
        out = 'Undefined symbols for architecture arm64:\n  "_foo", referenced from:\nld: symbol(s) not found\nclang: error: linker command failed with exit code 1'
        self.assertEqual(errors.classify_compile("c", out)[0], errors.UNRESOLVED)

    def test_c_warning_mentioning_error_is_skipped(self):
        out = "main.c:3:9: warning: unused variable 'error' [-Wunused-variable]\nmain.c:5:1: error: expected ';' after expression"
        cat, line = errors.classify_compile("c", out)
        self.assertEqual(cat, errors.SYNTAX)
        self.assertIn("5:1", line)

    def test_rust_lifetime_without_code(self):
        self.assertEqual(errors.classify_compile("rust", "error: lifetime may not live long enough")[0], errors.LIFETIME)
        self.assertEqual(errors.classify_compile("rust", "error[E0515]: cannot return reference to local variable")[0], errors.LIFETIME)

    def test_zig_syntax_vs_type(self):
        self.assertEqual(errors.classify_compile("zig", "main.zig:3:13: error: expected expression, found ';'")[0], errors.SYNTAX)
        self.assertEqual(errors.classify_compile("zig", "main.zig:3:13: error: expected type 'u8', found 'i64'")[0], errors.TYPE)
        self.assertEqual(errors.classify_compile("zig", "main.zig:185:37: error: expected unsigned integer type, found 'i64'")[0], errors.TYPE)
        self.assertEqual(errors.classify_compile("zig", "main.zig:2:5: error: type 'u8' cannot represent integer value '300'")[0], errors.TYPE)
        self.assertEqual(errors.classify_compile("zig", "main.zig:63:40: error: binary operator '*' has whitespace on one side, but not the other")[0], errors.SYNTAX)
        # stdlib churn: APIs that moved between Zig releases
        self.assertEqual(errors.classify_compile("zig", "main.zig:91:25: error: root source file struct 'posix' has no member named 'write'")[0], errors.NO_MEMBER)

    def test_go_syntax(self):
        self.assertEqual(errors.classify_compile("go", "main.go:1:1: expected 'package', found this")[0], errors.SYNTAX)
        self.assertEqual(errors.classify_compile("go", "./main.go:4:2: syntax error: unexpected }")[0], errors.SYNTAX)

    def test_go_member_vs_unresolved(self):
        self.assertEqual(errors.classify_compile("go", "./main.go:7:9: undefined: strings.Foo")[0], errors.NO_MEMBER)
        self.assertEqual(errors.classify_compile("go", "./main.go:7:9: undefined: foo")[0], errors.UNRESOLVED)

    def test_runtime_categories_are_shared_across_languages(self):
        def res(rc, err):
            return sandbox.ProcResult(rc, "", err, False, 0.1)
        self.assertEqual(errors.classify_runtime("rust", res(101, "thread 'main' panicked at src/main.rs:3:5")), "panic")
        self.assertEqual(errors.classify_runtime("zig", res(-signal.SIGABRT, "thread 1 panic: integer overflow")), "panic")
        self.assertEqual(errors.classify_runtime("go", res(2, "panic: runtime error: index out of range")), "panic")
        self.assertEqual(errors.classify_runtime("rust", res(-signal.SIGABRT, "thread 'main' has overflowed its stack")), "stack_overflow")
        self.assertEqual(errors.classify_runtime("python", res(1, "Traceback...\nRecursionError: maximum recursion depth")), "stack_overflow")
        self.assertEqual(errors.classify_runtime("go", res(2, "fatal error: all goroutines are asleep - deadlock!")), "fatal")
        self.assertEqual(errors.classify_runtime("c", res(-signal.SIGSEGV, "")), "segfault")


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def py(self, code, timeout=1.0):
        (self.dir / "p.py").write_text(code)
        return sandbox.run((languages.PY, "-I", "-S", "p.py"), self.dir, "", timeout=timeout)

    def test_cpu_limit(self):
        r = self.py("while True: pass\n", timeout=0.5)
        self.assertTrue(r.timed_out)

    def test_sleeping_does_not_burn_cpu_budget_but_wall_backstop_applies(self):
        r = self.py("import time; time.sleep(0.6); print('ok')\n", timeout=0.5)
        self.assertFalse(r.timed_out)  # 0.6 s wall but almost no CPU
        r = self.py("import time; time.sleep(10)\n", timeout=0.5)
        self.assertTrue(r.timed_out)  # wall backstop: 3x + 1 s
        self.assertLess(r.duration, 5)

    def test_orphans_are_killed(self):
        marker = self.dir / "alive"
        r = self.py(
            "import os, time\n"
            "if os.fork() == 0:\n"
            f"    time.sleep(1.5); open({str(marker)!r}, 'w').write('x')\n"
            "else:\n    print('parent done')\n"
        )
        self.assertTrue(r.ok)
        threading.Event().wait(2.0)
        self.assertFalse(marker.exists())

    def test_crash_leaves_no_core_dump(self):
        r = self.py("import resource; print(resource.getrlimit(resource.RLIMIT_CORE)[0])\n")
        self.assertEqual(r.stdout.strip(), "0")

    def test_secrets_not_in_child_env(self):
        import os
        os.environ["ANTHROPIC_API_KEY"] = "sk-test-should-not-leak"
        try:
            r = self.py("import os; print(os.environ.get('ANTHROPIC_API_KEY'))\n")
        finally:
            del os.environ["ANTHROPIC_API_KEY"]
        self.assertEqual(r.stdout.strip(), "None")

    def test_python_has_no_site_packages(self):
        r = self.py("import importlib.util as u; print(u.find_spec('anthropic') is None)\n")
        self.assertEqual(r.stdout.strip(), "True")


class Prompts(unittest.TestCase):
    def test_no_local_paths_in_prompts(self):
        home = str(Path.home())
        ex = LocalExecutor()
        for lang in languages.LANGUAGES.values():
            self.assertNotIn(home, runner.system_prompt(lang, ex.version(lang)), lang.name)

    def test_reference_sheet_is_appended_verbatim_and_off_by_default(self):
        plain = runner.system_prompt(RUST, "rustc 1.0")
        self.assertNotIn("Reference for", plain)
        sheet = "# Notes\n\n- use `{x}`\n\n- second"
        [lang] = languages.with_references([RUST], {"rust": sheet})
        self.assertEqual(runner.system_prompt(lang, "rustc 1.0"), f"{plain}\n\nReference for rustc 1.0:\n\n{sheet}\n")
        with self.assertRaises(SystemExit):
            languages.with_references([RUST], {"zig": sheet})

    def test_duplicate_languages_rejected(self):
        with self.assertRaises(SystemExit):
            languages.get("python,python")


class ScriptedModel:
    """Plays back a list of replies or exceptions."""

    def __init__(self, name, script):
        self.name, self.script, self.lock = name, list(script), threading.Lock()

    def generate(self, system, messages, *, task, lang):
        with self.lock:
            item = self.script.pop(0) if self.script else f"```python\n{REF}```"
        if isinstance(item, Exception):
            raise item
        if isinstance(item, Reply):
            return item
        return Reply(text=item, assistant_content=item)


class Runs(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        self._delays = runner.RETRY_DELAYS
        runner.RETRY_DELAYS = (0.01, 0.01)

    def tearDown(self):
        runner.RETRY_DELAYS = self._delays
        shutil.rmtree(self.out, ignore_errors=True)

    def go(self, model, samples=1, attempts=3, resume=None):
        return runner.run([INTERVALS], [PY], [model], samples, attempts, 2, self.out, "t", resume_dir=resume)

    def summary(self, run_dir):
        return report.summarize(run_dir)[1]["overall"][0]

    def test_transient_errors_are_retried(self):
        run_dir, problem = self.go(ScriptedModel("m", [RetryableModelError("529"), RetryableModelError("429")]))
        self.assertIsNone(problem)
        row = self.summary(run_dir)
        self.assertEqual((row["n"], row["pass@1"]), (1, 1.0))

    def test_exhausted_retries_exclude_sample_and_resume_reruns_it(self):
        model = ScriptedModel("m", [RetryableModelError("529")] * 3)
        run_dir, _ = self.go(model)
        self.assertEqual(report.summarize(run_dir)[1]["overall"], [])  # nothing scorable yet
        run_dir2, problem = self.go(ScriptedModel("m", []), resume=run_dir)
        self.assertEqual(run_dir2, run_dir)
        self.assertEqual(self.summary(run_dir)["n"], 1)

    def test_fatal_error_stops_run(self):
        run_dir, problem = self.go(ScriptedModel("m", [FatalModelError("400 bad request")] * 10), samples=4)
        self.assertIn("rejected", problem)

    def test_truncated_reply_is_its_own_status(self):
        cut = Reply(text="```python\nimport sys\nprint(", assistant_content="x", stop_reason="max_tokens")
        run_dir, _ = self.go(ScriptedModel("m", [cut]))
        rows = [json.loads(l) for l in (run_dir / "attempts.jsonl").read_text().splitlines()]
        self.assertEqual([r["status"] for r in rows], ["truncated", "pass"])
        self.assertEqual(self.summary(run_dir)["first_attempt"], {"truncated": 1})

    def test_wrong_then_right(self):
        wrong = "```python\nprint(0)\nprint(0)\n```"
        run_dir, _ = self.go(ScriptedModel("m", [wrong]))
        row = self.summary(run_dir)
        self.assertEqual((row["pass@1"], row["solved@3"], row["avg_attempts_when_solved"]), (0.0, 1.0, 2.0))


DOCKER_IMAGE = os.environ.get("LANGBENCH_TEST_IMAGE", "langbench-toolchains:2026.12")


def _have_image() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "image", "inspect", DOCKER_IMAGE], capture_output=True).returncode == 0


@unittest.skipUnless(_have_image(), f"Docker image {DOCKER_IMAGE} not available")
class Docker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The shared directory must be visible to the Docker VM (Colima/Docker Desktop share $HOME).
        cls.root = Path(tempfile.mkdtemp(dir=tasks.ROOT / "results" if (tasks.ROOT / "results").exists() else tasks.ROOT))
        try:
            cls.ex = DockerExecutor(DOCKER_IMAGE, cls.root, memory="1g")
        except SystemExit as e:  # e.g. the repository is not in a directory shared with the Docker VM
            shutil.rmtree(cls.root, ignore_errors=True)
            raise unittest.SkipTest(str(e))

    @classmethod
    def tearDownClass(cls):
        cls.ex.close()
        shutil.rmtree(cls.root, ignore_errors=True)

    def dir(self):
        return Path(tempfile.mkdtemp(dir=self.root))

    def test_all_toolchains_present(self):
        for lang in languages.LANGUAGES.values():
            self.assertTrue(self.ex.available(lang), lang.name)
            self.assertNotIn("unavailable", self.ex.version(lang))

    def test_runs_and_measures_like_local(self):
        d = self.dir()
        (d / "main.py").write_text("import sys; print(sum(map(int, sys.stdin.read().split())))\n")
        r = self.ex.run(("python3", "-I", "-S", "main.py"), d, "1 2 3\n", timeout=2)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "6"))
        r = self.ex.run(("python3", "-c", "while True: pass"), d, "", timeout=0.5)
        self.assertTrue(r.timed_out)

    def test_no_network(self):
        d = self.dir()
        code = "import socket\ntry:\n    socket.create_connection(('1.1.1.1', 53), timeout=2); print('online')\nexcept OSError:\n    print('offline')\n"
        r = self.ex.run(("python3", "-c", code), d, "", timeout=5)
        self.assertEqual(r.stdout.strip(), "offline")

    def test_files_written_in_container_belong_to_host_user(self):
        d = self.dir()
        self.ex.run(("sh", "-c", "echo hi > out.txt"), d, "", timeout=5)
        self.assertEqual((d / "out.txt").stat().st_uid, os.getuid())

    def test_end_to_end_run(self):
        out = self.dir()
        run_dir, problem = runner.run([INTERVALS], [languages.LANGUAGES["go"]], [ScriptedModel("m", [
            "```go\npackage main\nfunc main() {\n\tx := 1\n}\n```",  # Go rejects the unused variable
        ])], 1, 3, 1, out, "d", docker_image=DOCKER_IMAGE, docker_memory="1g")
        rows = [json.loads(l) for l in (run_dir / "attempts.jsonl").read_text().splitlines()]
        self.assertEqual((rows[0]["status"], rows[0]["category"]), ("compile_error", errors.UNUSED))
        cfg = json.loads((run_dir / "config.json").read_text())
        self.assertEqual(cfg["executor"]["kind"], "docker")
        self.assertIn("go1.", cfg["languages"]["go"]["version"])


if __name__ == "__main__":
    unittest.main()
