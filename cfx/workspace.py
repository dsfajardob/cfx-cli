"""Where problems live, which one is current, and how a command finds its problem."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from .fetch import UNRATED, find_saved, saved_title
from .runner import LANGUAGES, RunError, find_tests

STATE_FILE = ".cfx_state.json"
ROOT_MARKERS = (STATE_FILE, "pyproject.toml")
CODE = re.compile(r"^(\d+)([A-Za-z]\d*)$")  # 4A, 1950B, 2297D2


# --------------------------------------------------------------------------- #
# Root and state
# --------------------------------------------------------------------------- #

def find_root(start: Path | None = None) -> Path:
    """The nearest folder (from `start` upwards) holding .cfx_state.json or pyproject.toml."""
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if any((folder / marker).is_file() for marker in ROOT_MARKERS):
            return folder
    return here


def _load(root: Path) -> dict:
    try:
        return json.loads((root / STATE_FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(root: Path, state: dict) -> None:
    path = root / STATE_FILE
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def get_current(root: Path) -> str | None:
    return _load(root).get("current")


def set_current(root: Path, code: str) -> None:
    state = _load(root)
    state["current"] = code
    _save(root, state)


def record_result(root: Path, code: str, solution: str, passed: int, total: int) -> None:
    state = _load(root)
    runs = _runs(state.get("results", {}).get(code))
    runs[solution] = {"passed": passed, "total": total, "at": time.time()}
    state.setdefault("results", {})[code] = runs
    _save(root, state)


def _runs(entry: dict | None) -> dict:
    """{solution: {passed, total, at}} for one problem (tolerates the older one-run format)."""
    if not entry:
        return {}
    if "passed" in entry:  # old format: a single run
        return {entry["solution"]: {k: v for k, v in entry.items() if k != "solution"}}
    return dict(entry)


# --------------------------------------------------------------------------- #
# Saved problems
# --------------------------------------------------------------------------- #

def folder_code(folder: Path) -> str | None:
    """`800/4A_Watermelon` -> `4A` (only for folders that hold a fetched problem)."""
    if not (folder / "statement.md").is_file():
        return None
    code = folder.name.split("_", 1)[0]
    return code if CODE.match(code) else None


@dataclass
class LastRun:
    solution: str
    passed: int
    total: int
    outdated: bool  # the solution or the tests changed after this run

    @property
    def all_passed(self) -> bool:
        return self.passed == self.total


def _last_run(folder: Path, entry: dict | None, test_files: list[Path]) -> LastRun | None:
    """The run to show: main.* if it was tested, else the most recent; skip deleted files."""
    runs = {name: r for name, r in _runs(entry).items() if (folder / name).is_file()}
    if not runs:
        return None
    mains = {n: r for n, r in runs.items() if n.startswith("main.")}
    name, r = max((mains or runs).items(), key=lambda item: item[1].get("at", 0))
    at = r.get("at", 0) if isinstance(r.get("at"), (int, float)) else 0
    changed = [folder / name, *test_files]
    outdated = r["total"] != len(test_files) // 2 or any(f.stat().st_mtime > at for f in changed)
    return LastRun(name, r["passed"], r["total"], outdated)


@dataclass
class SavedProblem:
    code: str
    title: str
    rating: str  # folder name: "800" or "unrated"
    folder: Path
    solutions: list[str]
    tests: int
    custom_tests: int
    last_run: LastRun | None
    current: bool


def _sort_key(p: SavedProblem):
    rating = int(p.rating) if p.rating.isdigit() else float("inf")
    m = CODE.match(p.code)
    return (rating, int(m.group(1)), m.group(2)) if m else (rating, 0, p.code)


def list_problems(root: Path) -> list[SavedProblem]:
    state = _load(root)
    current, results = state.get("current"), state.get("results", {})
    problems = []
    for folder in root.glob("*/*"):
        if not folder.parent.name.isdigit() and folder.parent.name != UNRATED:
            continue
        code = folder_code(folder)
        if code is None:
            continue
        tests = find_tests(folder)
        problems.append(SavedProblem(
            code=code,
            title=saved_title(folder),
            rating=folder.parent.name,
            folder=folder,
            solutions=sorted(f.name for f in folder.iterdir()
                             if f.is_file() and f.suffix.lower() in LANGUAGES),
            tests=len(tests),
            custom_tests=sum(not t.sample for t in tests),
            last_run=_last_run(folder, results.get(code),
                               [f for t in tests for f in (t.input, t.expected)]),
            current=code == current,
        ))
    return sorted(problems, key=_sort_key)


# --------------------------------------------------------------------------- #
# Which problem / file a command works on
# --------------------------------------------------------------------------- #

class Source(StrEnum):
    ARGUMENT = "argument"  # the user named it (code or path)
    CWD = "cwd"  # we are inside a problem folder
    CURRENT = "current"  # the last fetched problem


def _by_code(root: Path, code: str) -> Path:
    m = CODE.match(code)
    normalised = f"{m.group(1)}{m.group(2).upper()}"
    saved = find_saved(root, normalised)
    if not saved:
        raise RunError(f"Problem {normalised} hasn't been fetched. See `cfx list` for the ones you have.")
    return saved[0]


def resolve_problem(problem: str | None, root: Path) -> tuple[Path, Source]:
    """The problem folder: named by code or path, else the cwd, else the current problem."""
    if problem:
        path = Path(problem)
        if path.is_dir():
            return path.resolve(), Source.ARGUMENT
        if CODE.match(problem):
            return _by_code(root, problem), Source.ARGUMENT
        raise RunError(f"'{problem}' is neither a folder nor a problem code like 4A.")
    cwd = Path.cwd()
    if (cwd / "statement.md").is_file():
        return cwd, Source.CWD
    current = get_current(root)
    if current is None:
        raise RunError(
            "No problem selected. Fetch one (`cfx fetch <url>` makes it the current problem), "
            "cd into a problem folder, or name it: `cfx test 4A`."
        )
    saved = find_saved(root, current)
    if not saved:
        raise RunError(f"The current problem {current} is no longer in {root}. Fetch it again or pick another.")
    return saved[0], Source.CURRENT


def resolve_test_target(target: str | None, problem: str | None, root: Path) -> tuple[Path, Source]:
    """What `cfx test` runs: a path, a problem code, or a file inside the selected problem."""
    if target and problem is None:
        path = Path(target)
        if path.exists():
            return path, Source.ARGUMENT
        if CODE.match(target):
            return _by_code(root, target), Source.ARGUMENT
    folder, source = resolve_problem(problem, root)
    if target:
        path = folder / target
        if not path.exists():
            raise RunError(f"{target} not found in {folder}.")
        return path, source
    return folder, source
