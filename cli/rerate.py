"""Move problems out of unrated/ once Codeforces has assigned them a rating."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .fetch import UNRATED, FetchError, ProblemId, fetch_problemset, move_problem, parse_url

URL_LINE = re.compile(r"^- \*\*URL:\*\* (\S+)", re.M)
RATING_LINE = re.compile(r"^(- \*\*Rating:\*\* ).*$", re.M)
FOLDER_CODE = re.compile(r"^(\d+)([A-Za-z]\d*)_")


@dataclass
class Rerated:
    src: Path
    dest: Path | None  # None: still unrated (or skipped)
    reason: str = ""


def problem_id(folder: Path) -> ProblemId | None:
    """Read the problem id from statement.md's URL line, else from the folder name."""
    m = URL_LINE.search((folder / "statement.md").read_text(encoding="utf-8"))
    if m:
        try:
            return parse_url(m.group(1))
        except FetchError:
            pass
    m = FOLDER_CODE.match(folder.name)
    return ProblemId(int(m.group(1)), m.group(2).upper()) if m else None


def set_rating(statement: Path, rating: int) -> None:
    text = statement.read_text(encoding="utf-8")
    statement.write_text(RATING_LINE.sub(rf"\g<1>{rating}", text, count=1), encoding="utf-8")


def rerate(root: Path, dry_run: bool = False) -> list[Rerated]:
    unrated = root / UNRATED
    folders = sorted(d for d in unrated.glob("*") if (d / "statement.md").is_file()) if unrated.is_dir() else []
    if not folders:
        return []
    problems = fetch_problemset()
    if problems is None:
        raise FetchError("Could not reach the Codeforces API to look up ratings.")

    results = []
    for folder in folders:
        pid = problem_id(folder)
        if pid is None:
            results.append(Rerated(folder, None, "could not tell which problem this is"))
            continue
        if pid.gym:
            results.append(Rerated(folder, None, "gym problems are never rated"))
            continue
        rating = (problems.get((pid.contest, pid.index)) or {}).get("rating")
        if not rating:
            results.append(Rerated(folder, None, "not rated yet"))
            continue
        dest = root / str(rating) / folder.name
        if not dry_run:
            try:
                move_problem(folder, dest)
            except FetchError as e:
                results.append(Rerated(folder, None, str(e)))
                continue
            set_rating(dest / "statement.md", rating)
        results.append(Rerated(folder, dest))
    return results
