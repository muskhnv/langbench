"""Where model-written code is built and run.

LocalExecutor: on this machine, with whatever toolchains are installed.
DockerExecutor: inside the pinned toolchain image (docker/Dockerfile), one container per run,
    with no network, a memory limit and the host user's uid. Each command runs through the
    same sandbox code inside the container, so CPU-time limits and measurements are identical.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

from langbench import sandbox
from langbench.languages import PY, Language
from langbench.sandbox import ProcResult

PACKAGE_DIR = Path(__file__).resolve().parent


class LocalExecutor:
    kind = "local"

    def __init__(self) -> None:
        self._versions: dict[str, str] = {}

    @staticmethod
    def _resolve(cmd) -> tuple[str, ...]:
        cmd = tuple(cmd)
        return (PY, *cmd[1:]) if cmd and cmd[0] == "python3" else cmd

    def run(self, cmd, cwd: Path, stdin_text: str = "", timeout: float = 5.0,
            env: dict[str, str] | None = None, limit: str = "cpu") -> ProcResult:
        return sandbox.run(self._resolve(cmd), cwd, stdin_text, timeout, env, limit)

    def available(self, lang: Language) -> bool:
        return shutil.which(self._resolve((lang.tool,))[0]) is not None

    def version(self, lang: Language) -> str:
        if lang.name not in self._versions:
            try:
                # Same environment as the builds, so shims (rustup, zvm, GOTOOLCHAIN) resolve identically.
                p = subprocess.run(
                    self._resolve(lang.version_cmd), capture_output=True, text=True, timeout=30,
                    env=sandbox.child_env(lang.env), cwd=tempfile.gettempdir(),
                )
                self._versions[lang.name] = lang.format_version(p.stdout or p.stderr)
            except (OSError, subprocess.TimeoutExpired):
                self._versions[lang.name] = "unavailable"
        return self._versions[lang.name]

    def describe(self) -> dict:
        import platform
        return {"kind": "local", "os": platform.platform()}

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class DockerExecutor:
    kind = "docker"

    def __init__(self, image: str, workdir: Path, memory: str = "8g", pids: int = 4096):
        if shutil.which("docker") is None:
            raise SystemExit("docker not found on PATH")
        self.image = image
        self.workdir = Path(workdir).resolve()
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.name = f"langbench-{uuid.uuid4().hex[:12]}"
        self._versions: dict[str, str] = {}
        self._lock = threading.Lock()
        inspect = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{.Id}} {{json .RepoDigests}}", image],
            capture_output=True, text=True,
        )
        if inspect.returncode != 0:
            raise SystemExit(f"Docker image {image!r} not found. Build it with: docker build -t {image} docker/")
        image_id, _, digests = inspect.stdout.strip().partition(" ")
        self.image_id, self.repo_digests = image_id, json.loads(digests or "[]")
        cmd = [
            "docker", "run", "-d", "--rm", "--name", self.name,
            "--network", "none",  # model-written code gets no network
            "--memory", memory, "--memory-swap", memory, "--pids-limit", str(pids),
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--security-opt", "no-new-privileges",
            "-v", f"{self.workdir}:{self.workdir}",  # same path inside and outside
            "-v", f"{PACKAGE_DIR}:/opt/langbench/langbench:ro",
            "-e", "PYTHONPATH=/opt/langbench",
            image, "sleep", "infinity",
        ]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"could not start container: {p.stderr.strip()}")
        self.memory = memory
        probe = self._exec(["sh", "-c", f'test -w "{self.workdir}" && echo ok'])
        if probe.stdout.strip() != "ok":
            self.close()
            raise SystemExit(
                f"the container cannot write to {self.workdir}. With Colima or Docker Desktop, make sure "
                "this directory is shared with the VM and writable."
            )

    def _exec(self, cmd: list[str], timeout: float | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(["docker", "exec", self.name, *cmd], capture_output=True, text=True, timeout=timeout)

    def run(self, cmd, cwd: Path, stdin_text: str = "", timeout: float = 5.0,
            env: dict[str, str] | None = None, limit: str = "cpu") -> ProcResult:
        cwd = Path(cwd).resolve()
        if not str(cwd).startswith(str(self.workdir)):
            raise ValueError(f"{cwd} is outside the directory shared with the container")
        stdin_file = cwd / f".stdin-{uuid.uuid4().hex[:8]}"
        stdin_file.write_text(stdin_text, encoding="utf-8")
        try:
            p = self._exec(
                ["python3", "-m", "langbench.sandbox", "--cwd", str(cwd), "--timeout", str(timeout),
                 "--limit", limit, "--env", json.dumps(env or {}), "--stdin-file", str(stdin_file), "--", *cmd],
                timeout=(timeout * 4 + 120) if limit == "cpu" else timeout + 120,
            )
        finally:
            stdin_file.unlink(missing_ok=True)
        if p.returncode != 0 or not p.stdout.startswith("{"):
            raise RuntimeError(f"container exec failed ({p.returncode}): {p.stderr.strip()[-500:]}")
        return ProcResult(**json.loads(p.stdout))

    def available(self, lang: Language) -> bool:
        return self._exec(["sh", "-c", f"command -v {lang.tool}"]).returncode == 0

    def version(self, lang: Language) -> str:
        with self._lock:
            if lang.name not in self._versions:
                with tempfile.TemporaryDirectory(dir=self.workdir) as d:
                    r = self.run(lang.version_cmd, Path(d), timeout=30, env=lang.env, limit="wall")
                self._versions[lang.name] = lang.format_version(r.stdout or r.stderr)
            return self._versions[lang.name]

    def describe(self) -> dict:
        return {"kind": "docker", "image": self.image, "image_id": self.image_id,
                "repo_digests": self.repo_digests, "memory": self.memory, "network": "none"}

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def make_executor(docker_image: str | None, workdir: Path, memory: str = "8g"):
    if docker_image:
        print(f"building and running code in Docker image {docker_image}", file=sys.stderr)
        return DockerExecutor(docker_image, workdir, memory)
    return LocalExecutor()
