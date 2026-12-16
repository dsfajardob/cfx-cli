"""Run a solution against the sample input(s) and compare with the expected output."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

BUILD_DIR = ".cf_build"


class RunError(Exception):
    pass


class Verdict(StrEnum):
    OK = "OK"  # output matches
    WA = "WA"  # wrong answer
    RE = "RE"  # runtime error (non-zero exit code)
    TLE = "TLE"  # time limit exceeded


@dataclass
class Result:
    name: str
    verdict: Verdict
    elapsed: float
    stdout: str
    stderr: str
    expected: str
    input: str


def find_samples(folder: Path) -> list[tuple[str, Path, Path]]:
    """Pairs input*.txt with expected_output*.txt sharing the same suffix."""
    pairs = []
    for inp in sorted(folder.glob("input*.txt"), key=_natural_key):
        suffix = inp.name[len("input"):]
        exp = folder / f"expected_output{suffix}"
        if exp.exists():
            pairs.append((inp.stem, inp, exp))
    return pairs


def _natural_key(p: Path):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.name)]


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise RunError(f"'{tool}' is not installed or not on PATH.")
    return path


def build_command(solution: Path) -> list[str]:
    """Compile if needed and return the command that runs the solution."""
    ext = solution.suffix.lower()
    build = solution.parent / BUILD_DIR
    if ext == ".py":
        return [sys.executable, str(solution)]
    if ext == ".js":
        return [_require("node"), str(solution)]
    if ext in (".cpp", ".cc", ".cxx", ".c"):
        compiler = _require("g++" if ext != ".c" else "gcc")
        std = "-std=c++17" if ext != ".c" else "-std=c11"
        build.mkdir(exist_ok=True)
        binary = build / solution.stem
        _compile([compiler, std, "-O2", "-o", str(binary), str(solution)])
        return [str(binary)]
    if ext == ".java":
        build.mkdir(exist_ok=True)
        _compile([_require("javac"), "-d", str(build), str(solution)])
        return [_require("java"), "-cp", str(build), solution.stem]
    raise RunError(f"Don't know how to run '{solution.name}' (supported: .py .cpp .c .java .js)")


def _compile(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RunError("Compilation failed:\n" + proc.stderr)


def outputs_match(actual: str, expected: str) -> bool:
    """Token comparison: ignores differences in spaces, newlines and trailing blanks."""
    return actual.split() == expected.split()


def run_one(cmd: list[str], name: str, inp: Path, exp: Path, timeout: float, cwd: Path) -> Result:
    data = inp.read_text(encoding="utf-8")
    expected = exp.read_text(encoding="utf-8")
    start = time.perf_counter()
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, text=True,
                              timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        return Result(name, Verdict.TLE, time.perf_counter() - start, out, "", expected, data)
    elapsed = time.perf_counter() - start
    if proc.returncode != 0:
        verdict = Verdict.RE
    elif outputs_match(proc.stdout, expected):
        verdict = Verdict.OK
    else:
        verdict = Verdict.WA
    return Result(name, verdict, elapsed, proc.stdout, proc.stderr, expected, data)


def resolve_solution(target: Path) -> Path:
    if target.is_dir():
        candidate = target / "main.py"
        if candidate.exists():
            return candidate
        mains = sorted(target.glob("main.*"))
        if mains:
            return mains[0]
        raise RunError(f"No main.py found in {target}. Pass the solution file explicitly.")
    if target.is_file():
        return target
    raise RunError(f"{target} does not exist.")


def run_tests(target: Path, timeout: float) -> tuple[Path, list[Result]]:
    solution = resolve_solution(target).resolve()
    folder = solution.parent
    samples = find_samples(folder)
    if not samples:
        raise RunError(f"No input*.txt / expected_output*.txt pairs found in {folder}")
    cmd = build_command(solution)
    return solution, [run_one(cmd, n, i, e, timeout, folder) for n, i, e in samples]
