"""Language adapters: how to build and run a single-file program in each language."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field, replace
from pathlib import Path


@dataclass(frozen=True, eq=False)
class Language:
    name: str
    display: str
    src: str  # file the model's code is written to
    compile: tuple[str, ...] | None  # None: interpreted, no build step
    run: tuple[str, ...]
    version_cmd: tuple[str, ...]
    fences: tuple[str, ...]  # accepted code-fence tags, first is preferred
    notes: str = ""  # extra rules shown to the model
    reference: str = ""  # reference sheet appended to the system prompt (--notes), empty by default
    env: dict[str, str] = field(default_factory=dict)

    @property
    def ext(self) -> str:
        return Path(self.src).suffix

    @property
    def tool(self) -> str:
        return (self.compile or self.run)[0]

    def build_cmd_str(self) -> str:
        """Build-and-run command as shown to the model."""
        parts = [" ".join(self.compile)] if self.compile else []
        return " && ".join(parts + [" ".join(self.run)])

    def format_version(self, raw: str) -> str:
        lines = raw.strip().splitlines()
        v = lines[0] if lines else "unknown"
        if self.name in ("c", "cpp"):
            v = f"{self.display} compiler: {v}"  # `cc --version` doesn't say which language it's for
        elif self.display.lower() not in v.lower():
            v = f"{self.display} {v}"  # e.g. `zig version` prints a bare "0.17.1"
        return v


# Commands name the interpreter "python3"; the local executor maps it to the interpreter running
# langbench (so the prompt never contains a local path), the Docker image has its own python3.
PY = sys.executable

LANGUAGES: dict[str, Language] = {
    lang.name: lang
    for lang in [
        Language(
            name="python",
            display="Python",
            src="main.py",
            # -I -S: isolated mode, no site-packages: only the standard library is importable
            compile=("python3", "-I", "-S", "-m", "py_compile", "main.py"),
            run=("python3", "-I", "-S", "main.py"),
            version_cmd=("python3", "--version"),
            fences=("python", "python3", "py"),
        ),
        Language(
            name="go",
            display="Go",
            src="main.go",
            compile=("go", "build", "-trimpath", "-o", "prog", "main.go"),
            run=("./prog",),
            version_cmd=("go", "version"),
            fences=("go", "golang"),
            notes="- Use `package main`.",
            env={"GOTOOLCHAIN": "local", "CGO_ENABLED": "0"},
        ),
        Language(
            name="rust",
            display="Rust",
            src="main.rs",
            compile=("rustc", "--edition", "2024", "-O", "-C", "overflow-checks=on", "-o", "prog", "main.rs"),
            run=("./prog",),
            version_cmd=("rustc", "--version"),
            fences=("rust", "rs"),
            notes="- No Cargo, no external crates.",
        ),
        Language(
            name="c",
            display="C",
            src="main.c",
            compile=("cc", "-std=c17", "-O2", "-Wall", "-o", "prog", "main.c", "-lm"),
            run=("./prog",),
            version_cmd=("cc", "--version"),
            fences=("c",),
        ),
        Language(
            name="cpp",
            display="C++",
            src="main.cpp",
            compile=("c++", "-std=c++20", "-O2", "-Wall", "-o", "prog", "main.cpp"),
            run=("./prog",),
            version_cmd=("c++", "--version"),
            fences=("cpp", "c++", "cxx"),
        ),
        Language(
            name="zig",
            display="Zig",
            src="main.zig",
            compile=("zig", "build-exe", "main.zig", "-O", "ReleaseSafe", "-femit-bin=prog"),
            run=("./prog",),
            version_cmd=("zig", "version"),
            fences=("zig",),
        ),
    ]
}


def get(names: str) -> list[Language]:
    if names == "all":
        return list(LANGUAGES.values())
    out = []
    for n in names.split(","):
        n = n.strip()
        if n not in LANGUAGES:
            raise SystemExit(f"unknown language {n!r}; known: {', '.join(LANGUAGES)}")
        if LANGUAGES[n] in out:
            raise SystemExit(f"language {n!r} listed twice")
        out.append(LANGUAGES[n])
    return out


def with_references(langs: list[Language], references: dict[str, str]) -> list[Language]:
    """The same languages, with a reference sheet attached to those named in `references`."""
    unknown = set(references) - {lang.name for lang in langs}
    if unknown:
        raise SystemExit(f"--notes for a language that is not in the run: {', '.join(sorted(unknown))}")
    return [replace(lang, reference=references.get(lang.name, "")) for lang in langs]
