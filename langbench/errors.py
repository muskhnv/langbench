"""Map compiler and runtime failures to language-neutral categories.

Categories let us compare *why* models fail across languages, e.g. how much of
Rust's failure rate is the borrow checker, or how often a model calls a method
that doesn't exist (often a hallucinated stdlib API).
"""

from __future__ import annotations

import re
import signal

from langbench.sandbox import ProcResult

# Compile-time categories
SYNTAX = "syntax"
UNRESOLVED = "unresolved"  # undeclared name, missing import/header, link error
TYPE = "type"
BORROW = "borrow"  # ownership, moves, aliasing
LIFETIME = "lifetime"
MUTABILITY = "mutability"
UNUSED = "unused"  # unused variable/import treated as an error (Go, Zig)
NO_MEMBER = "no_member"  # method/field/member does not exist (stdlib or own type)
OTHER = "other"

_RUST_CODES = {
    BORROW: "E0382 E0499 E0502 E0503 E0505 E0506 E0507 E0508 E0509 E0373 E0716 E0597 E0713 E0521",
    LIFETIME: "E0106 E0261 E0310 E0495 E0515 E0621 E0623 E0700 E0759",
    MUTABILITY: "E0384 E0594 E0596",
    TYPE: "E0061 E0060 E0107 E0277 E0282 E0283 E0308 E0369 E0605 E0606 E0614 E0600 E0604",
    UNRESOLVED: "E0412 E0423 E0425 E0432 E0433 E0583",
    NO_MEMBER: "E0560 E0599 E0603 E0609 E0616 E0624",
}
RUST_CODE_CATEGORY = {code: cat for cat, codes in _RUST_CODES.items() for code in codes.split()}

# (regex, category); first match wins, so order matters.
_RULES: dict[str, list[tuple[str, str]]] = {
    "go": [
        (r"declared and not used|imported and not used|declared but not used", UNUSED),
        (r"syntax error|expected '[^']+', found|expected \w+, found|illegal character|newline in string", SYNTAX),
        (r"has no field or method|undefined \(type|undefined: [A-Za-z_]\w*\.\w+", NO_MEMBER),
        (r"undefined:|could not import|cannot find package|is not in std", UNRESOLVED),
        (r"cannot use|mismatched types|invalid operation|assignment mismatch|cannot convert|not enough arguments|too many arguments", TYPE),
        (r"cannot assign", MUTABILITY),
    ],
    "c": [
        (r"Undefined symbols|undefined reference|undefined symbol|linker command failed", UNRESOLVED),
        (r"use of undeclared identifier|unknown type name|implicit declaration|file not found|undeclared", UNRESOLVED),
        (r"no member named", NO_MEMBER),
        (r"incompatible|cannot initialize|invalid operands|no viable|no matching|cannot convert|too few arguments|too many arguments", TYPE),
        (r"read-only variable|cannot assign to", MUTABILITY),
        (r"expected|extraneous|unterminated", SYNTAX),
    ],
    "zig": [
        (r"unused local variable|unused function parameter|unused local constant|unused capture|pointless discard", UNUSED),
        (r"local variable is never mutated|cannot assign to constant", MUTABILITY),
        (r"has no member named|no field named|no field or member function named|has no member function", NO_MEMBER),
        (r"use of undeclared identifier|unable to load|not found", UNRESOLVED),
        (r"expected type|expected [\w ]*type, found|cannot represent|type mismatch|incompatible types|cannot cast|cannot coerce|expected \d+ argument", TYPE),
        (r"expected|invalid token|unexpected|whitespace on one side", SYNTAX),
    ],
}
_RULES["cpp"] = _RULES["c"]


def first_error_line(lang: str, output: str) -> str:
    lines = output.splitlines()

    def first(pattern: str) -> str | None:
        return next((ln.strip() for ln in lines if re.search(pattern, ln)), None)

    if lang == "rust":
        found = next(
            (ln.strip() for ln in lines
             if ln.startswith("error") and "aborting due to" not in ln and "could not compile" not in ln),
            None,
        )
    elif lang == "go":
        found = first(r"^\S+\.go:\d+:\d+: ") or first(r"^\S+\.go:\d+: ")
    elif lang == "python":
        found = next((ln.strip() for ln in lines if re.match(r"^\w*Error\b", ln.strip())), None)
    elif lang in ("c", "cpp"):
        # A real diagnostic, not a warning that happens to mention "error"; then linker output.
        found = first(r":\d+:\d+: (fatal )?error:") or first(r"Undefined symbols|undefined reference") or first(r"\berror:")
    elif lang == "zig":
        found = first(r": error: ") or first(r"\berror\b")
    else:
        found = first(r"\berror\b")
    return found or next((ln.strip() for ln in lines if ln.strip()), "")


def classify_compile(lang: str, output: str) -> tuple[str, str]:
    """Return (category, first error line) for a failed build."""
    line = first_error_line(lang, output)
    if lang == "rust":
        m = re.match(r"error\[(E\d{4})\]", line)
        if m:
            return RUST_CODE_CATEGORY.get(m.group(1), OTHER), line
        if re.search(r"lifetime may not live long enough|borrowed data escapes|does not live long enough", line):
            return LIFETIME, line
        if re.search(r"expected|unexpected|delimiter|unterminated", line):
            return SYNTAX, line
        if "linking with" in line:
            return UNRESOLVED, line
        return OTHER, line
    if lang == "python":
        return (SYNTAX if "Error" in line else OTHER), line
    for pattern, cat in _RULES.get(lang, []):
        if re.search(pattern, line):
            return cat, line
    return OTHER, line


def classify_runtime(lang: str, res: ProcResult) -> str:
    """Category for a program that built but did not exit cleanly. Same names in every language."""
    if res.timed_out:
        return "timeout"
    err = res.stderr
    if re.search(r"overflowed its stack|stack overflow|goroutine stack exceeds|RecursionError", err):
        return "stack_overflow"
    sig = res.signal
    if sig == signal.SIGXFSZ:
        return "output_limit"
    # Language-level panics: Rust "panicked at", Zig "panic:", Go "panic:" (exit 2 or SIGABRT)
    if re.search(r"panicked at|\bpanic: ", err):
        return "panic"
    if lang == "go" and "fatal error:" in err:
        return "fatal"
    if sig is not None:
        return {
            signal.SIGSEGV: "segfault",
            signal.SIGBUS: "segfault",
            signal.SIGABRT: "abort",  # C assert / abort()
            signal.SIGFPE: "fpe",
            signal.SIGILL: "trap",  # e.g. UB the compiler turned into a trap
            signal.SIGTRAP: "trap",
            signal.SIGKILL: "killed",
        }.get(sig, f"signal_{sig}")
    if lang == "python" and "Traceback" in err:
        return "exception"
    if lang == "zig" and "error:" in err:
        return "error_return"  # main returned an error
    return "exit_nonzero"
