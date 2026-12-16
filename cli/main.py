"""cf — fetch Codeforces problems and test solutions against their samples."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .fetch import FetchError, fetch
from .rerate import rerate
from .report import render
from .runner import RunError, Verdict, add_test, run_tests


def cmd_fetch(args: argparse.Namespace) -> int:
    problem, folder, moved_from = fetch(args.url, Path(args.root), args.html, args.force)
    if moved_from:
        print(f"Moved {moved_from} -> {folder} (rating is now {problem.rating or 'unrated'})")
    print(f"Saved {problem.pid.code}. {problem.name} "
          f"(rating {problem.rating or 'unrated'}, {len(problem.samples)} sample(s))")
    print(f"  -> {folder}")
    print(f"Write your solution in {folder / 'main.py'} and run: uv run cf test {folder}")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    run = run_tests(Path(args.target), args.timeout, args.only)
    print(render(run, args.verbose))
    return 0 if all(r.verdict is Verdict.OK for r in run.results) else 1


def _read_text(value: str | None, what: str, name: str) -> str:
    """A flag value (with \\n meaning newline), or text typed/pasted on stdin."""
    if value is not None:
        return value.replace("\\n", "\n")
    if sys.stdin.isatty():
        print(f"{what} for test '{name}' (paste it, then press Ctrl-D on an empty line):",
              file=sys.stderr)
    text = sys.stdin.read()
    if not text.strip():
        raise RunError(f"No {what.lower()} given.")
    return text


def cmd_addtest(args: argparse.Namespace) -> int:
    if args.input is None and args.expected is None and not sys.stdin.isatty():
        raise RunError("Give at least one of -i/-e when piping into cf addtest.")
    input_text = _read_text(args.input, "Input", args.name)
    expected_text = _read_text(args.expected, "Expected output", args.name)
    inp, exp = add_test(Path(args.dir), args.name, input_text, expected_text, args.force)
    print(f"Added test '{args.name}': {inp.name} + {exp.name}")
    print(f"Run it with: uv run cf test   (or only this one: uv run cf test --only {args.name})")
    return 0


def cmd_rerate(args: argparse.Namespace) -> int:
    results = rerate(Path(args.root), args.dry_run)
    if not results:
        print("Nothing to do: no problems under unrated/.")
        return 0
    verb = "would move" if args.dry_run else "moved"
    for r in results:
        if r.dest:
            print(f"{verb}  {r.src} -> {r.dest}")
        else:
            print(f"kept   {r.src} ({r.reason})")
    moved = sum(r.dest is not None for r in results)
    print(f"\n{moved}/{len(results)} {verb}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cf", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fetch", help="download a problem into <rating>/<problem>/")
    f.add_argument("url", help="Codeforces problem URL")
    f.add_argument("--root", default=".", help="where to create the <rating> folders (default: current dir)")
    f.add_argument("--html", type=Path, help="use a saved copy of the problem page instead of downloading it")
    f.add_argument("--force", action="store_true", help="overwrite an existing statement/samples")
    f.set_defaults(func=cmd_fetch)

    t = sub.add_parser("test", help="run a solution against the samples")
    t.add_argument("target", nargs="?", default=".",
                   help="solution file, or a problem folder containing main.py (default: current dir)")
    t.add_argument("--timeout", type=float, metavar="SECONDS",
                   help="time limit per test (default: the problem's limit from statement.md, else 5)")
    t.add_argument("--only", metavar="NAME", help="run a single test, e.g. 'sample 2' or 'w_2'")
    t.add_argument("-v", "--verbose", action="store_true", help="show input and output for passing tests too")
    t.set_defaults(func=cmd_test)

    a = sub.add_parser("addtest", help="add a custom test case next to the samples")
    a.add_argument("name", help="test name, e.g. w_2 (creates input_w_2.txt and expected_output_w_2.txt)")
    a.add_argument("-i", "--input", help="test input; \\n starts a new line (prompted for if omitted)")
    a.add_argument("-e", "--expected", help="expected output; \\n starts a new line (prompted for if omitted)")
    a.add_argument("--dir", default=".", help="problem folder (default: current dir)")
    a.add_argument("--force", action="store_true", help="replace a test with the same name")
    a.set_defaults(func=cmd_addtest)

    r = sub.add_parser("rerate", help="move problems out of unrated/ once Codeforces rates them")
    r.add_argument("--root", default=".", help="folder holding the <rating> folders (default: current dir)")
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


if __name__ == "__main__":
    sys.exit(main())
