"""cf — fetch Codeforces problems and test solutions against their samples."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .fetch import FetchError, fetch
from .rerate import rerate
from .runner import RunError, Verdict, run_tests

COLORS = {
    Verdict.OK: "\033[32m",
    Verdict.WA: "\033[31m",
    Verdict.RE: "\033[35m",
    Verdict.TLE: "\033[33m",
}
RESET = "\033[0m"


def _color(verdict: Verdict) -> str:
    if not sys.stdout.isatty():
        return verdict
    return f"{COLORS[verdict]}{verdict}{RESET}"


def _block(title: str, text: str) -> str:
    body = text.rstrip("\n") or "(empty)"
    return f"  --- {title} ---\n" + "\n".join("  " + line for line in body.splitlines())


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
    solution, results = run_tests(Path(args.target), args.timeout)
    print(f"Testing {solution}")
    for r in results:
        print(f"[{_color(r.verdict)}] {r.name}  ({r.elapsed * 1000:.0f} ms)")
        if r.verdict is not Verdict.OK or args.verbose:
            print(_block("input", r.input))
            print(_block("expected", r.expected))
            print(_block("got", r.stdout))
            if r.stderr.strip():
                print(_block("stderr", r.stderr))
    passed = sum(r.verdict is Verdict.OK for r in results)
    print(f"\n{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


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
    t.add_argument("--timeout", type=float, default=5.0, help="seconds per test (default: 5)")
    t.add_argument("-v", "--verbose", action="store_true", help="show output for passing tests too")
    t.set_defaults(func=cmd_test)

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
