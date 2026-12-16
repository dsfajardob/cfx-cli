"""Run a solution against the sample input(s) and compare with the expected output."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

BUILD_DIR = ".cf_build"
DEFAULT_LIMIT = 5.0  # seconds, when statement.md has no time limit
TEST_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
SEPARATOR = "---"  # splits input from expected output in `cf addtest`

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".c": "C11",
    ".cpp": "C++17", ".cc": "C++17", ".cxx": "C++17", ".java": "Java",
}


class RunError(Exception):
    pass


class Verdict(StrEnum):
    OK = "OK"  # output matches
    WA = "WA"  # wrong answer
    RE = "RE"  # runtime error (non-zero exit code)
    TLE = "TLE"  # time limit exceeded


@dataclass
class ProblemInfo:
    """What statement.md says about the problem (all optional)."""
    title: str | None = None
    rating: str | None = None
    time_limit: float | None = None  # seconds


@dataclass
class TestCase:
    name: str  # "sample", "sample 2", or the custom name ("w_2")
    input: Path
    expected: Path
    sample: bool


@dataclass
class Result:
    test: TestCase
    verdict: Verdict
    elapsed: float
    stdout: str
    stderr: str
    expected: str
    input: str
    returncode: int | None = None
    killed: bool = False  # ran so long it had to be stopped


@dataclass
class TestRun:
    solution: Path
    language: str
    problem: ProblemInfo
    limit: float
    limit_source: str  # "statement.md", "--timeout" or "default"
    results: list[Result] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Discovering the problem and its tests
# --------------------------------------------------------------------------- #

def read_problem_info(folder: Path) -> ProblemInfo:
    statement = folder / "statement.md"
    if not statement.is_file():
        return ProblemInfo()
    text = statement.read_text(encoding="utf-8")
    title = re.search(r"^# (.+)$", text, re.M)
    rating = re.search(r"^- \*\*Rating:\*\* (.+)$", text, re.M)
    limit = re.search(r"^- \*\*Time limit:\*\* ([\d.]+) seconds?", text, re.M)
    return ProblemInfo(
        title=title.group(1).strip() if title else None,
        rating=rating.group(1).strip() if rating else None,
        time_limit=float(limit.group(1)) if limit else None,
    )


def find_tests(folder: Path) -> list[TestCase]:
    """Pairs input<suffix>.txt with expected_output<suffix>.txt.

    input.txt / input_1.txt ... are the samples from Codeforces; any other suffix
    (input_w_2.txt) is a custom test named after the suffix (w_2).
    """
    tests = []
    for inp in sorted(folder.glob("input*.txt"), key=_natural_key):
        suffix = inp.name[len("input"):-len(".txt")]
        exp = folder / f"expected_output{suffix}.txt"
        if not exp.exists():
            continue
        label = suffix.lstrip("_")
        if label == "":
            tests.append(TestCase("sample", inp, exp, sample=True))
        elif label.isdigit():
            tests.append(TestCase(f"sample {label}", inp, exp, sample=True))
        else:
            tests.append(TestCase(label, inp, exp, sample=False))
    return sorted(tests, key=lambda t: not t.sample)  # samples first, stable otherwise


def _natural_key(p: Path):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.name)]


def resolve_solution(target: Path) -> Path:
    if target.is_dir():
        candidate = target / "main.py"
        if candidate.exists():
            return candidate
        mains = sorted(target.glob("main.*"))
        if mains:
            return mains[0]
        raise RunError(f"No solution in {target} yet: create main.py there (or main.cpp, main.java, …), "
                       "or name the file, e.g. `cf test brute.py`.")
    if target.is_file():
        return target
    raise RunError(f"{target} does not exist.")


# --------------------------------------------------------------------------- #
# Building and running
# --------------------------------------------------------------------------- #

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


def run_one(cmd: list[str], test: TestCase, limit: float, cwd: Path) -> Result:
    data = test.input.read_text(encoding="utf-8")
    expected = test.expected.read_text(encoding="utf-8")
    # Let a slow solution finish (up to ~2x the limit) so you can see how slow it is.
    kill_after = limit * 2 + 1
    start = time.perf_counter()
    try:
        proc = subprocess.run(cmd, input=data, capture_output=True, text=True,
                              timeout=kill_after, cwd=cwd)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        return Result(test, Verdict.TLE, time.perf_counter() - start, out, err,
                      expected, data, killed=True)
    elapsed = time.perf_counter() - start
    if proc.returncode != 0:
        verdict = Verdict.RE
    elif elapsed > limit:
        verdict = Verdict.TLE
    elif outputs_match(proc.stdout, expected):
        verdict = Verdict.OK
    else:
        verdict = Verdict.WA
    return Result(test, verdict, elapsed, proc.stdout, proc.stderr, expected, data,
                  returncode=proc.returncode)


def run_tests(target: Path, timeout: float | None = None, only: str | None = None) -> TestRun:
    solution = resolve_solution(target).resolve()
    folder = solution.parent
    tests = find_tests(folder)
    if only:
        tests = [t for t in tests if t.name == only]
        if not tests:
            names = ", ".join(t.name for t in find_tests(folder)) or "none"
            raise RunError(f"No test named '{only}' in {folder} (available: {names})")
    if not tests:
        raise RunError(f"No input*.txt / expected_output*.txt pairs found in {folder}")

    problem = read_problem_info(folder)
    if timeout is not None:
        limit, source = timeout, "--timeout"
    elif problem.time_limit is not None:
        limit, source = problem.time_limit, "statement.md"
    else:
        limit, source = DEFAULT_LIMIT, "default"

    run = TestRun(solution, LANGUAGES.get(solution.suffix.lower(), solution.suffix),
                  problem, limit, source)
    cmd = build_command(solution)
    run.results = [run_one(cmd, t, limit, folder) for t in tests]
    return run


# --------------------------------------------------------------------------- #
# Custom tests
# --------------------------------------------------------------------------- #

def add_test(folder: Path, name: str, input_text: str, expected_text: str,
             force: bool = False) -> tuple[Path, Path]:
    if not TEST_NAME.match(name) or name.isdigit():
        raise RunError(
            f"Invalid test name '{name}': use letters, digits, '_' or '-', "
            "and not only digits (those are reserved for the Codeforces samples)."
        )
    if not folder.is_dir():
        raise RunError(f"{folder} is not a folder.")
    inp = folder / f"input_{name}.txt"
    exp = folder / f"expected_output_{name}.txt"
    if (inp.exists() or exp.exists()) and not force:
        raise RunError(f"Test '{name}' already exists in {folder.resolve()}. Use --force to replace it.")
    inp.write_text(_normalise(input_text), encoding="utf-8")
    exp.write_text(_normalise(expected_text), encoding="utf-8")
    return inp, exp


def split_case(text: str) -> tuple[str, str]:
    """Split one pasted block into (input, expected) at the first line that is only ---."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == SEPARATOR:
            input_text, expected_text = "\n".join(lines[:i]), "\n".join(lines[i + 1:])
            break
    else:
        raise RunError(
            f"Separate the input from the expected output with a line containing only {SEPARATOR}, e.g.\n"
            f"  X..\n  ...\n  ..X\n  {SEPARATOR}\n  YES"
        )
    if not input_text.strip():
        raise RunError(f"The input (before {SEPARATOR}) is empty.")
    if not expected_text.strip():
        raise RunError(f"The expected output (after {SEPARATOR}) is empty.")
    return input_text, expected_text


def _normalise(text: str) -> str:
    return text.strip("\n") + "\n"
