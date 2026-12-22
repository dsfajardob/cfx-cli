"""Turn a TestRun into readable terminal output."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .runner import Result, TestRun, Verdict

MAX_INPUT_LINES = 10
MAX_DIFF_ROWS = 15
MAX_STDERR_LINES = 15
MAX_CELL = 40
INDENT = " " * 6

_COLORS = {
    Verdict.OK: "32", Verdict.WA: "31", Verdict.RE: "35", Verdict.TLE: "33",
    "dim": "2", "bold": "1", "red": "31", "yellow": "33",
}


def _use_color() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text: str, style: str | Verdict) -> str:
    if not _use_color():
        return text
    return f"\033[{_COLORS[style]}m{text}\033[0m"


def _ms(seconds: float) -> str:
    return f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.2f} s"


def _limit(seconds: float) -> str:
    return f"{seconds:g} s"


def _lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.rstrip().splitlines()]


def display_path(path: Path) -> str:
    """Relative to the current folder when that's short, else absolute."""
    rel = os.path.relpath(path.resolve(), Path.cwd().resolve())
    return rel if rel.count("..") <= 2 else str(path.resolve())


def _cell(text: str, width: int) -> str:
    if len(text) > width:
        text = text[: width - 1] + "…"
    return text.ljust(width)


# --------------------------------------------------------------------------- #
# Blocks shown under a failing test
# --------------------------------------------------------------------------- #

def _block(title: str, text: str, max_lines: int, file_hint: str = "") -> list[str]:
    lines = _lines(text)
    out = [f"{INDENT}{title}:"]
    if not lines:
        out.append(f"{INDENT}  {paint('(empty)', 'dim')}")
        return out
    out += [f"{INDENT}  {line}" for line in lines[:max_lines]]
    if len(lines) > max_lines:
        more = f"… {len(lines) - max_lines} more lines"
        out.append(f"{INDENT}  {paint(more + (f' (see {file_hint})' if file_hint else ''), 'dim')}")
    return out


def _tail(title: str, text: str, max_lines: int) -> list[str]:
    lines = _lines(text)
    out = [f"{INDENT}{title}:"]
    if len(lines) > max_lines:
        out.append(f"{INDENT}  {paint(f'… {len(lines) - max_lines} earlier lines', 'dim')}")
    out += [f"{INDENT}  {line}" for line in lines[-max_lines:]]
    return out


def _diff(expected: str, got: str) -> list[str]:
    """Side-by-side expected/got, starting near the first line that differs."""
    exp, out = _lines(expected), _lines(got)
    if not out:
        return [f"{INDENT}output: {paint('(nothing printed)', 'red')}",
                *_block("expected", expected, MAX_INPUT_LINES)]
    n = max(len(exp), len(out))
    differs = [i for i in range(n) if
               (exp[i].split() if i < len(exp) else None) != (out[i].split() if i < len(out) else None)]
    first = differs[0] if differs else 0
    start = max(0, first - 2)
    end = min(n, start + MAX_DIFF_ROWS)

    rows = range(start, end)
    missing = "(missing)"
    width = min(MAX_CELL, max([len(missing)] + [len(exp[i]) for i in rows if i < len(exp)]))
    num_w = max(len("line"), len(str(end)))
    result = [f"{INDENT}{'line'.rjust(num_w)}  {_cell('expected', width)}  got"]
    if start > 0:
        result.append(f"{INDENT}{paint(f'… {start} matching lines', 'dim')}")
    for i in rows:
        e_shown = _cell(exp[i], width) if i < len(exp) else paint(missing.ljust(width), "dim")
        g_shown = out[i] if i < len(out) else paint(missing, "dim")
        marker = paint("  <- differs", "red") if i in differs else ""
        result.append(f"{INDENT}{str(i + 1).rjust(num_w)}  {e_shown}  {g_shown}{marker}")
    if end < n:
        result.append(f"{INDENT}{paint(f'… {n - end} more lines', 'dim')}")
    if len(exp) != len(out):
        result.append(f"{INDENT}{paint(f'expected {len(exp)} lines, got {len(out)}', 'dim')}")
    return result


def _details(r: Result, run: TestRun, verbose: bool) -> list[str]:
    hint = r.test.input.name
    if r.verdict is Verdict.OK:
        if not verbose:
            return []
        return _block("input", r.input, MAX_INPUT_LINES, hint) + _block("output", r.stdout, MAX_INPUT_LINES)

    lines = _block("input", r.input, MAX_INPUT_LINES, hint)
    if r.verdict is Verdict.WA:
        lines += _diff(r.expected, r.stdout)
    elif r.verdict is Verdict.RE:
        lines.append(f"{INDENT}exit code: {r.returncode}")
        lines += _tail("error", r.stderr, MAX_STDERR_LINES) if r.stderr.strip() else []
    elif r.verdict is Verdict.TLE:
        if r.killed:
            lines.append(f"{INDENT}stopped after {_ms(r.elapsed)}, limit is {_limit(run.limit)}")
        else:
            correct = "correct" if r.stdout.split() == r.expected.split() else "wrong"
            lines.append(f"{INDENT}took {_ms(r.elapsed)}, limit is {_limit(run.limit)} "
                         f"(the output was {correct})")
        if r.stdout.strip():
            lines += _block("output so far" if r.killed else "output", r.stdout, MAX_INPUT_LINES)
    if r.verdict is not Verdict.RE and r.stderr.strip():
        lines += _tail("stderr", r.stderr, MAX_STDERR_LINES)
    return lines


# --------------------------------------------------------------------------- #
# Whole report
# --------------------------------------------------------------------------- #

def render(run: TestRun, verbose: bool = False, note: str = "", problem_arg: str = "") -> str:
    p = run.problem
    header = p.title or run.solution.parent.name
    facts = []
    if p.rating:
        facts.append(f"rating {p.rating}")
    source = "" if run.limit_source == "statement.md" else f" ({run.limit_source})"
    facts.append(f"time limit {_limit(run.limit)}{source}")
    out = [paint(header, "bold") + paint("  ·  " + "  ·  ".join(facts), "dim"),
           f"Solution: {display_path(run.solution)} ({run.language})"
           + (paint(f"  ·  {note}", "dim") if note else ""), ""]

    name_w = max(len(r.test.name) for r in run.results)
    for r in run.results:
        tag = paint(f"[{r.verdict}]".ljust(5), r.verdict)
        kind = "" if r.test.sample else paint("  custom", "dim")
        out.append(f"{tag} {r.test.name.ljust(name_w)}  {_ms(r.elapsed).rjust(7)}{kind}")
        details = _details(r, run, verbose)
        if details:
            out += details + [""]

    passed = [r for r in run.results if r.verdict is Verdict.OK]
    failed = [r for r in run.results if r.verdict is not Verdict.OK]
    if out[-1] != "":
        out.append("")
    if failed:
        names = ", ".join(f"{r.test.name} ({r.verdict})" for r in failed)
        out.append(paint(f"{len(passed)}/{len(run.results)} passed", Verdict.WA) + f"  ·  failed: {names}")
    else:
        out.append(paint(f"{len(run.results)}/{len(run.results)} passed", Verdict.OK))
        if all(r.test.sample for r in run.results):
            out.append(paint("Samples only cover a few cases: add your own with "
                             f"`uv run cfx addtest <name>{problem_arg}` (paste the input, Ctrl-D, then the expected output, Ctrl-D).", "dim"))
    return "\n".join(out)
