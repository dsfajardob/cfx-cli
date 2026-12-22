"""cfx — fetch Codeforces problems and test solutions against their samples."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .fetch import FetchError, FetchStatus, fetch
from .report import display_path, paint, render
from .rerate import rerate
from .runner import RunError, Verdict, add_test, run_tests
from .workspace import (
    LastRun, Source, find_root, folder_code, get_current, list_problems, record_result,
    resolve_problem, resolve_test_target, set_current,
)


def _root(args: argparse.Namespace) -> Path:
    return Path(args.root).resolve() if args.root else find_root()


_rel = display_path


# --------------------------------------------------------------------------- #
# fetch / list
# --------------------------------------------------------------------------- #

def cmd_fetch(args: argparse.Namespace) -> int:
    root = _root(args)
    res = fetch(args.url, root, args.html, args.force)
    rating = res.rating or "unrated"
    if res.status is FetchStatus.EXISTING:
        print(f"{res.title} is already saved (rating {rating}): {_rel(res.folder)}")
        print(paint("Nothing downloaded. Use --force to download the statement and samples again.", "dim"))
    elif res.status is FetchStatus.MOVED:
        print(f"{res.title} now has a rating: moved {_rel(res.moved_from)} -> {_rel(res.folder)}")
    else:
        if res.moved_from:
            print(f"Moved {_rel(res.moved_from)} -> {_rel(res.folder)}")
        verb = "Saved" if res.status is FetchStatus.NEW else "Downloaded again"
        print(f"{verb} {res.title} (rating {rating}, {res.samples} sample(s)): {_rel(res.folder)}")
    set_current(root, res.code)
    print(f"Current problem: {res.code}. `uv run cfx test` and `uv run cfx addtest` now use it from any folder.")
    return 0


def _last_result(run: LastRun | None) -> str:
    if run is None:
        return paint("not run", "dim")
    text = f"{run.passed}/{run.total} passed"
    if not run.solution.startswith("main."):
        text += f" ({run.solution})"
    if run.outdated:
        return paint(text + ", outdated: re-run", "yellow")
    return paint(text, Verdict.OK if run.all_passed else Verdict.WA)


def cmd_list(args: argparse.Namespace) -> int:
    root = _root(args)
    problems = list_problems(root)
    if not problems:
        print(f"No problems fetched yet in {root}. Start with: uv run cfx fetch <url>")
        return 0

    rows = []
    for p in problems:
        name = p.title.split(". ", 1)[1] if p.title.startswith(f"{p.code}. ") else p.title
        tests = f"{p.tests}" + (f" ({p.custom_tests} yours)" if p.custom_tests else "")
        rows.append(("*" if p.current else "", p.code, name, p.rating, ", ".join(p.solutions) or "-",
                     tests, _last_result(p.last_run)))

    headers = ("", "problem", "name", "rating", "solution", "tests", "last test")
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers[:-1])]
    widths[2] = min(widths[2], 32)

    def line(cells) -> str:
        parts = [cells[0].ljust(widths[0]), cells[1].ljust(widths[1]),
                 (cells[2][:31] + "…" if len(cells[2]) > 32 else cells[2]).ljust(widths[2]),
                 cells[3].rjust(widths[3]), cells[4].ljust(widths[4]), cells[5].ljust(widths[5]), cells[6]]
        return "  ".join(parts)

    print(paint(line(headers), "dim"))
    for r in rows:
        print(paint(line(r), "bold") if r[0] else line(r))

    solved = sum(1 for p in problems if p.last_run and p.last_run.all_passed and not p.last_run.outdated)
    print(f"\n{len(problems)} problem(s), {solved} passing all their tests")
    current = next((p for p in problems if p.current), None)
    if current:
        print(f"* current problem: {current.code} ({_rel(current.folder)}), used when you don't name one")
    elif get_current(root):
        print(f"The current problem {get_current(root)} is no longer saved here.")
    return 0


# --------------------------------------------------------------------------- #
# test / addtest
# --------------------------------------------------------------------------- #

SOURCE_NOTE = {Source.CURRENT: "current problem", Source.CWD: "this folder", Source.ARGUMENT: ""}


def cmd_test(args: argparse.Namespace) -> int:
    root = _root(args)
    target, source = resolve_test_target(args.target, args.problem, root)
    run = run_tests(target, args.timeout, args.only)
    code = folder_code(run.solution.parent)
    # Outside the problem's folder, a bare `cfx addtest` would hit the current problem instead.
    problem_arg = f" -p {code}" if code and source is Source.ARGUMENT and Path.cwd() != run.solution.parent else ""
    print(render(run, args.verbose, note=SOURCE_NOTE[source], problem_arg=problem_arg))
    passed = sum(r.verdict is Verdict.OK for r in run.results)
    if code and args.only is None:  # a partial run would make the summary misleading
        record_result(root, code, run.solution.name, passed, len(run.results))
    return 0 if passed == len(run.results) else 1


def _flag_text(text: str | None, file: Path | None, what: str) -> str | None:
    """A part given on the command line: -i/-e text (\\n = newline) or -I/-E file."""
    if text is not None and file is not None:
        raise RunError(f"Give the {what} either as text or as a file, not both.")
    if file is not None:
        if not file.is_file():
            raise RunError(f"{file} is not a file.")
        return file.read_text(encoding="utf-8")
    return None if text is None else text.replace("\\n", "\n")


def _lines(n: int) -> str:
    return f"{n} line" + ("" if n == 1 else "s")


def _paste(what: str, step: str) -> str:
    """Read one part from stdin; in a terminal, prompt for it and end it with Ctrl-D."""
    interactive = sys.stdin.isatty()
    if interactive:
        print(f"{step}Paste the {what.upper()}, then press Enter and Ctrl-D:", file=sys.stderr)
    text = sys.stdin.read()
    if not text.strip():
        raise RunError(f"Nothing was pasted for the {what}, so no test was added.")
    if interactive:
        count = len(text.strip("\n").splitlines())
        print(paint(f"  got {_lines(count)} of {what}", "dim") + "\n", file=sys.stderr)
    return text


def _preview(path: Path, max_lines: int = 10) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    shown = [f"    {line}" for line in lines[:max_lines]]
    if len(lines) > max_lines:
        shown.append(f"    … {len(lines) - max_lines} more lines")
    return [f"  {path.name} ({_lines(len(lines))})"] + shown


def cmd_addtest(args: argparse.Namespace) -> int:
    root = _root(args)
    folder, source = resolve_problem(args.problem, root)
    code = folder_code(folder) or folder.name

    input_text = _flag_text(args.input, args.input_file, "input")
    expected_text = _flag_text(args.expected, args.expected_file, "expected output")

    if input_text is None and expected_text is None:
        # Two steps, separated by Ctrl-D: no marker line, so any content is safe.
        if not sys.stdin.isatty():
            raise RunError(
                "Piped input can only fill one part. Give the other as a flag, e.g.\n"
                f"  uv run cfx addtest {args.name} -e YES < input.txt\n"
                f"or give both as files: uv run cfx addtest {args.name} -I input.txt -E output.txt"
            )
        print(f"New test '{args.name}' for {code}, in 2 steps (Ctrl-C cancels, nothing is saved).\n",
              file=sys.stderr)
        input_text = _paste("input", "Step 1/2. ")
        expected_text = _paste("expected output", "Step 2/2. ")
    elif input_text is None:
        input_text = _paste("input", "")
    elif expected_text is None:
        expected_text = _paste("expected output", "")

    inp, exp = add_test(folder, args.name, input_text, expected_text, args.force)
    where = {Source.CWD: " (this folder)", Source.CURRENT: f" (current problem, {_rel(folder)})",
             Source.ARGUMENT: f" ({_rel(folder)})"}[source]
    print(f"Added test '{args.name}' to {code}{where}")
    print("\n".join(_preview(inp) + _preview(exp)))
    target = "" if source is not Source.ARGUMENT else f" {code}"
    print(f"Run it: uv run cfx test{target} --only {args.name}   (or all tests: uv run cfx test{target})")
    return 0


# --------------------------------------------------------------------------- #
# rerate
# --------------------------------------------------------------------------- #

def cmd_rerate(args: argparse.Namespace) -> int:
    results = rerate(_root(args), args.dry_run)
    if not results:
        print("Nothing to do: no problems under unrated/.")
        return 0
    verb = "would move" if args.dry_run else "moved"
    for r in results:
        if r.dest:
            print(f"{verb}  {_rel(r.src)} -> {_rel(r.dest)}")
        else:
            print(f"kept   {_rel(r.src)} ({r.reason})")
    moved = sum(r.dest is not None for r in results)
    print(f"\n{moved}/{len(results)} {verb}")
    return 0


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="folder holding the <rating> folders "
                                       "(default: the repo root, found from the current folder)")

    parser = argparse.ArgumentParser(prog="cfx", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fetch", parents=[common],
                       help="download a problem into <rating>/<problem>/ and make it the current problem")
    f.add_argument("url", help="Codeforces problem URL")
    f.add_argument("--html", type=Path, help="use a saved copy of the problem page instead of downloading it")
    f.add_argument("--force", action="store_true", help="download again even if the problem is already saved")
    f.set_defaults(func=cmd_fetch)

    ls = sub.add_parser("list", parents=[common], help="show the fetched problems and the current one")
    ls.set_defaults(func=cmd_list)

    t = sub.add_parser(
        "test", parents=[common], help="run a solution against the samples and your tests",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Which problem is tested (first match wins):\n"
            "  cfx test 4A | cfx test 800/4A_Watermelon | cfx test path/to/sol.cpp   named explicitly\n"
            "  cfx test            inside a problem folder: that problem\n"
            "  cfx test            anywhere else: the current problem (last fetched)\n"
            "  cfx test brute.py   a file of the problem chosen as above (or with -p 4A)"
        ),
    )
    t.add_argument("target", nargs="?",
                   help="problem code (4A), problem folder, or solution file (default: main.py of the problem)")
    t.add_argument("-p", "--problem", metavar="CODE", help="problem the target file belongs to, e.g. 4A")
    t.add_argument("--timeout", type=float, metavar="SECONDS",
                   help="time limit per test (default: the problem's limit from statement.md, else 5)")
    t.add_argument("--only", metavar="NAME", help="run a single test, e.g. 'sample 2' or 'w_2'")
    t.add_argument("-v", "--verbose", action="store_true", help="show input and output for passing tests too")
    t.set_defaults(func=cmd_test)

    a = sub.add_parser(
        "addtest", parents=[common], help="add a custom test case next to the samples",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Add a custom test case (input_NAME.txt + expected_output_NAME.txt) to the "
                    "problem you're in, or else the current problem (last fetched).",
        epilog=(
            "Without flags it asks in two steps; Ctrl-D ends each one:\n\n"
            "  $ uv run cfx addtest middle\n"
            "  Step 1/2. Paste the INPUT, then press Enter and Ctrl-D:\n"
            "  X..\n  ...\n  ..X\n  <Ctrl-D>\n"
            "  Step 2/2. Paste the EXPECTED OUTPUT, then press Enter and Ctrl-D:\n"
            "  YES\n  <Ctrl-D>\n\n"
            "From files or scripts:  -I input.txt -E output.txt   or   -e YES < input.txt"
        ),
    )
    a.add_argument("name", help="test name, e.g. w_2 (creates input_w_2.txt and expected_output_w_2.txt)")
    a.add_argument("-i", "--input", metavar="TEXT", help="test input as text; \\n starts a new line")
    a.add_argument("-e", "--expected", metavar="TEXT", help="expected output as text; \\n starts a new line")
    a.add_argument("-I", "--input-file", type=Path, metavar="FILE", help="read the test input from FILE")
    a.add_argument("-E", "--expected-file", type=Path, metavar="FILE", help="read the expected output from FILE")
    a.add_argument("-p", "--problem", "--dir", dest="problem", metavar="CODE",
                   help="problem code (4A) or folder (default: this folder's problem, else the current one)")
    a.add_argument("--force", action="store_true", help="replace a test with the same name")
    a.set_defaults(func=cmd_addtest)

    r = sub.add_parser("rerate", parents=[common], help="move problems out of unrated/ once Codeforces rates them")
    r.add_argument("--dry-run", action="store_true", help="only show what would be moved")
    r.set_defaults(func=cmd_rerate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FetchError, RunError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nCancelled, nothing was saved.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
