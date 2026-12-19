"""Run untrusted programs with time and output limits.

This is NOT a security boundary: it limits CPU time and output size, strips
secrets from the environment and kills the whole process group afterwards.
There is no memory limit on macOS. Run the benchmark inside a container or VM
if you don't trust the model output.
"""

from __future__ import annotations

import math
import os
import signal
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT_BYTES = 16 * 1024 * 1024
FSIZE_BLOCKS = 131072  # `ulimit -f` blocks (512 B or 1 KiB depending on shell): 64-128 MiB
POLL = 0.005

# Only these variables reach the child, so API keys never leak into generated code.
_PASS_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "USER", "SDKROOT", "DEVELOPER_DIR")


@dataclass
class ProcResult:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool
    duration: float  # wall clock, seconds
    cpu: float = 0.0  # user + system CPU time of the program, seconds
    truncated: bool = False

    @property
    def signal(self) -> int | None:
        if self.returncode is not None and self.returncode < 0:
            return -self.returncode
        return None

    @property
    def ok(self) -> bool:
        return not self.timed_out and self.returncode == 0


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: os.environ[k] for k in _PASS_ENV if k in os.environ}
    env.setdefault("LANG", "C.UTF-8")
    if extra:
        env.update(extra)
    return env


def _read(path: Path) -> tuple[str, bool]:
    with open(path, "rb") as f:
        data = f.read(MAX_OUTPUT_BYTES + 1)
    truncated = len(data) > MAX_OUTPUT_BYTES
    return data[:MAX_OUTPUT_BYTES].decode("utf-8", errors="replace"), truncated


def _kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run(
    cmd: tuple[str, ...] | list[str],
    cwd: Path,
    stdin_text: str = "",
    timeout: float = 5.0,
    env: dict[str, str] | None = None,
    limit: str = "cpu",
) -> ProcResult:
    """Run `cmd` with stdin/stdout/stderr redirected to files.

    limit="cpu": `timeout` is a CPU-time budget (user + system), the usual judge
    rule; it doesn't depend on machine load from parallel jobs. Wall time is only
    a backstop (3x) against programs that sleep or block.
    limit="wall": `timeout` is wall-clock time (used for compilers, which are
    multi-threaded).
    """
    cwd = Path(cwd)
    # I/O files live in a private temp dir, not in cwd: cwd may be a slow shared mount (Docker on macOS),
    # and file-system overhead there would be charged to the program as CPU time.
    io_dir = Path(tempfile.mkdtemp(prefix="langbench-io-"))
    in_path, out_path, err_path = io_dir / "stdin", io_dir / "stdout", io_dir / "stderr"
    in_path.write_text(stdin_text, encoding="utf-8")
    if limit == "cpu":
        cpu_backstop, wall = math.ceil(timeout * 2) + 1, timeout * 3 + 1
    else:
        cpu_backstop, wall = math.ceil(timeout * 16) + 1, timeout
    wrapped = ["/bin/sh", "-c", f'ulimit -c 0; ulimit -t {cpu_backstop}; ulimit -f {FSIZE_BLOCKS}; exec "$@"', "sh", *cmd]
    t0 = time.monotonic()
    wall_out = False
    with open(in_path, "rb") as fin, open(out_path, "wb") as fout, open(err_path, "wb") as ferr:
        p = subprocess.Popen(
            wrapped, cwd=cwd, stdin=fin, stdout=fout, stderr=ferr,
            env=child_env(env), start_new_session=True,
        )
        # wait4 gives the program's own resource usage (`exec` replaced the shell).
        while True:
            pid, status, usage = os.wait4(p.pid, os.WNOHANG)
            if pid:
                break
            if time.monotonic() - t0 > wall:
                wall_out = True
                _kill_group(p.pid)
                pid, status, usage = os.wait4(p.pid, 0)
                break
            time.sleep(POLL)
        p.returncode = os.waitstatus_to_exitcode(status)
        _kill_group(p.pid)  # also reap anything the program forked and left behind
    duration = time.monotonic() - t0
    cpu = usage.ru_utime + usage.ru_stime
    stdout, t1 = _read(out_path)
    stderr, t2 = _read(err_path)
    shutil.rmtree(io_dir, ignore_errors=True)
    rc = p.returncode
    timed_out = wall_out or (rc is not None and -rc == signal.SIGXCPU)
    if limit == "cpu" and cpu > timeout:
        timed_out = True
    return ProcResult(rc, stdout, stderr, timed_out, duration, cpu, t1 or t2)


def _main(argv: list[str] | None = None) -> int:
    """Entry point used inside the Docker image: run one command, print the ProcResult as JSON.

    python3 -m langbench.sandbox --cwd DIR --timeout S --limit cpu --env JSON --stdin-file F -- CMD...
    """
    import argparse
    import dataclasses
    import json
    import sys

    p = argparse.ArgumentParser()
    p.add_argument("--cwd", required=True)
    p.add_argument("--timeout", type=float, required=True)
    p.add_argument("--limit", default="cpu")
    p.add_argument("--env", default="{}")
    p.add_argument("--stdin-file", default=None)
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    a = p.parse_args(argv)
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    stdin_text = Path(a.stdin_file).read_text(encoding="utf-8") if a.stdin_file else ""
    res = run(cmd, Path(a.cwd), stdin_text, a.timeout, json.loads(a.env), a.limit)
    json.dump(dataclasses.asdict(res), sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
