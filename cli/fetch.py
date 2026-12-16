"""Download a Codeforces problem and lay it out as <rating>/<problem>/ files."""

from __future__ import annotations

import json
import re
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify

USER_AGENT = "codeforces-cli/0.1 (personal practice tool)"
API_PROBLEMS = "https://codeforces.com/api/problemset.problems"

URL_PATTERNS = [
    re.compile(r"/problemset/problem/(?P<contest>\d+)/(?P<index>[A-Za-z0-9]+)"),
    re.compile(r"/(?P<kind>contest|gym)/(?P<contest>\d+)/problem/(?P<index>[A-Za-z0-9]+)"),
]


class FetchError(Exception):
    pass


@dataclass
class ProblemId:
    contest: int
    index: str
    gym: bool = False

    @property
    def code(self) -> str:
        return f"{self.contest}{self.index}"

    @property
    def url(self) -> str:
        if self.gym:
            return f"https://codeforces.com/gym/{self.contest}/problem/{self.index}"
        return f"https://codeforces.com/problemset/problem/{self.contest}/{self.index}"


@dataclass
class Problem:
    pid: ProblemId
    name: str
    rating: int | None
    tags: list[str]
    time_limit: str
    memory_limit: str
    legend: str
    input_spec: str
    output_spec: str
    note: str
    samples: list[tuple[str, str]] = field(default_factory=list)


def parse_url(url: str) -> ProblemId:
    for pattern in URL_PATTERNS:
        m = pattern.search(url)
        if m:
            gym = m.groupdict().get("kind") == "gym"
            return ProblemId(int(m["contest"]), m["index"].upper(), gym)
    raise FetchError(
        f"Not a recognised Codeforces problem URL: {url}\n"
        "Expected e.g. https://codeforces.com/problemset/problem/4/A "
        "or https://codeforces.com/contest/4/problem/A"
    )


def _http_get(url: str, timeout: float = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_problemset() -> dict[tuple[int, str], dict] | None:
    """Every problemset problem from the official API, keyed by (contestId, index)."""
    try:
        data = json.loads(_http_get(API_PROBLEMS, timeout=30))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    if data.get("status") != "OK":
        return None
    return {(p["contestId"], p["index"]): p for p in data["result"]["problems"] if "contestId" in p}


def fetch_metadata(pid: ProblemId) -> dict | None:
    """Rating, name and tags from the official API (None if unavailable)."""
    if pid.gym:
        return None
    problems = fetch_problemset()
    return problems.get((pid.contest, pid.index)) if problems else None


def fetch_page(pid: ProblemId) -> str:
    try:
        html = _http_get(pid.url)
    except urllib.error.HTTPError as e:
        raise FetchError(_blocked_msg(pid, f"HTTP {e.code}")) from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise FetchError(f"Could not reach Codeforces: {e}") from None
    if "problem-statement" not in html:
        raise FetchError(_blocked_msg(pid, "no problem statement in the response"))
    return html


def _blocked_msg(pid: ProblemId, reason: str) -> str:
    return (
        f"Could not download the problem page ({reason}). Codeforces often puts\n"
        "automated requests behind a Cloudflare check. Workaround:\n"
        f"  1. Open {pid.url} in your browser\n"
        "  2. Save the page (Cmd+S, 'Webpage, HTML Only') e.g. as page.html\n"
        f"  3. Run: cf fetch {pid.url} --html page.html"
    )


# --------------------------------------------------------------------------- #
# HTML -> Markdown
# --------------------------------------------------------------------------- #

def _to_md(node: Tag | None) -> str:
    if node is None:
        return ""
    md = markdownify(
        str(node),
        heading_style="ATX",
        escape_underscores=False,
        escape_asterisks=False,
        bullets="-",
    )
    md = md.replace("$$$$$$", "$$").replace("$$$", "$")  # MathJax delimiters
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip()


def _pre_text(pre: Tag) -> str:
    """Sample <pre> blocks: either one <div> per line or text with <br>."""
    lines = pre.find_all("div", class_=re.compile(r"test-example-line"))
    if lines:
        text = "\n".join(div.get_text() for div in lines)
    else:
        for br in pre.find_all("br"):
            br.replace_with("\n")
        text = pre.get_text()
    text = "\n".join(line.rstrip() for line in text.strip("\n").splitlines())
    return text + "\n"


def _limit(header: Tag, cls: str) -> str:
    div = header.find("div", class_=cls)
    if not div:
        return ""
    title = div.find("div", class_="property-title")
    if title:
        title.extract()
    return div.get_text(" ", strip=True)


def parse_problem(html: str, pid: ProblemId, meta: dict | None) -> Problem:
    soup = BeautifulSoup(html, "html.parser")
    st = soup.find("div", class_="problem-statement")
    if st is None:
        raise FetchError("The HTML does not contain a Codeforces problem statement.")

    header = st.find("div", class_="header")
    title = header.find("div", class_="title").get_text(strip=True) if header else ""
    page_name = re.sub(r"^[A-Za-z0-9]+\.\s*", "", title)

    def section(cls: str) -> Tag | None:
        div = st.find("div", class_=cls, recursive=False)
        if div:
            heading = div.find("div", class_="section-title")
            if heading:
                heading.extract()
        return div

    # The legend is the first direct child <div> that has no class.
    legend = next(
        (d for d in st.find_all("div", recursive=False) if not d.get("class")), None
    )

    samples: list[tuple[str, str]] = []
    sample_block = st.find("div", class_="sample-test")
    if sample_block:
        ins = sample_block.select("div.input pre")
        outs = sample_block.select("div.output pre")
        samples = [(_pre_text(i), _pre_text(o)) for i, o in zip(ins, outs)]

    rating = meta.get("rating") if meta else None
    if rating is None:  # fall back to the "*1200" difficulty tag on the page
        for tag in soup.select("span.tag-box"):
            m = re.fullmatch(r"\*(\d+)", tag.get_text(strip=True))
            if m:
                rating = int(m.group(1))
    tags = meta.get("tags", []) if meta else [
        t.get_text(strip=True) for t in soup.select("span.tag-box")
        if not t.get_text(strip=True).startswith("*")
    ]

    return Problem(
        pid=pid,
        name=(meta or {}).get("name") or page_name or pid.code,
        rating=rating,
        tags=tags,
        time_limit=_limit(header, "time-limit") if header else "",
        memory_limit=_limit(header, "memory-limit") if header else "",
        legend=_to_md(legend),
        input_spec=_to_md(section("input-specification")),
        output_spec=_to_md(section("output-specification")),
        note=_to_md(section("note")),
        samples=samples,
    )


# --------------------------------------------------------------------------- #
# Writing files
# --------------------------------------------------------------------------- #

def slug(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s-]+", "_", text).strip("_") or "problem"


def render_markdown(p: Problem) -> str:
    out = [f"# {p.pid.code}. {p.name}", ""]
    out.append(f"- **URL:** {p.pid.url}")
    out.append(f"- **Rating:** {p.rating if p.rating else 'unrated'}")
    if p.tags:
        out.append(f"- **Tags:** {', '.join(p.tags)}")
    if p.time_limit:
        out.append(f"- **Time limit:** {p.time_limit}")
    if p.memory_limit:
        out.append(f"- **Memory limit:** {p.memory_limit}")
    out += ["", "## Statement", "", p.legend, "", "## Input", "", p.input_spec,
            "", "## Output", "", p.output_spec, ""]
    if p.samples:
        out += ["## Examples", ""]
        for i, (inp, exp) in enumerate(p.samples, 1):
            label = f" {i}" if len(p.samples) > 1 else ""
            out += [f"**Input{label}**", "", "```", inp.rstrip("\n"), "```", "",
                    f"**Output{label}**", "", "```", exp.rstrip("\n"), "```", ""]
    if p.note:
        out += ["## Note", "", p.note, ""]
    return "\n".join(out)


def sample_filenames(n: int) -> list[tuple[str, str]]:
    if n == 1:
        return [("input.txt", "expected_output.txt")]
    return [(f"input_{i}.txt", f"expected_output_{i}.txt") for i in range(1, n + 1)]


UNRATED = "unrated"


def rating_dir(rating: int | None) -> str:
    return str(rating) if rating else UNRATED


def find_saved(root: Path, code: str) -> list[Path]:
    """Folders under any <rating>/ dir that already hold problem `code` (e.g. 2297F)."""
    return sorted(d for d in root.glob(f"*/{code}_*") if (d / "statement.md").is_file())


def move_problem(src: Path, dest: Path) -> None:
    """Move a whole problem folder (solutions included); drop the old rating dir if empty."""
    if dest.exists():
        raise FetchError(f"Cannot move {src} to {dest}: the destination already exists.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    if not any(src.parent.iterdir()):
        src.parent.rmdir()


def write_problem(p: Problem, root: Path, force: bool = False) -> tuple[Path, Path | None]:
    """Write statement and samples. Returns (folder, previous folder if it was moved)."""
    folder = root / rating_dir(p.rating) / slug(f"{p.pid.code}_{p.name}")
    moved_from = None
    elsewhere = [d for d in find_saved(root, p.pid.code) if d.resolve() != folder.resolve()]
    if len(elsewhere) > 1 or (elsewhere and folder.exists()):
        found = ", ".join(str(d) for d in elsewhere + ([folder] if folder.exists() else []))
        raise FetchError(f"{p.pid.code} is saved in more than one place ({found}). Merge them by hand.")
    if elsewhere:
        # The rating (or name) changed since the last fetch: relocate it, solutions included.
        moved_from = elsewhere[0]
        move_problem(moved_from, folder)
    elif (folder / "statement.md").exists() and not force:
        raise FetchError(f"{folder} already exists. Use --force to download it again.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "statement.md").write_text(render_markdown(p), encoding="utf-8")
    for (inp, exp), (in_name, out_name) in zip(p.samples, sample_filenames(len(p.samples))):
        (folder / in_name).write_text(inp, encoding="utf-8")
        (folder / out_name).write_text(exp, encoding="utf-8")
    return folder, moved_from


RATING_LINE = re.compile(r"^(- \*\*Rating:\*\* ).*$", re.M)
TITLE_LINE = re.compile(r"^# (.+)$", re.M)


def set_rating(statement: Path, rating: int) -> None:
    text = statement.read_text(encoding="utf-8")
    statement.write_text(RATING_LINE.sub(rf"\g<1>{rating}", text, count=1), encoding="utf-8")


def saved_title(folder: Path) -> str:
    m = TITLE_LINE.search((folder / "statement.md").read_text(encoding="utf-8"))
    return m.group(1).strip() if m else folder.name


class FetchStatus(StrEnum):
    NEW = "new"  # downloaded for the first time
    REFRESHED = "refreshed"  # downloaded again with --force
    MOVED = "moved"  # already saved; moved because its rating changed
    EXISTING = "existing"  # already saved; nothing to do


@dataclass
class FetchResult:
    code: str
    title: str  # "4A. Watermelon"
    rating: int | None
    folder: Path
    status: FetchStatus
    moved_from: Path | None = None
    samples: int | None = None  # only known when the page was downloaded


def fetch(url: str, root: Path, html_file: Path | None = None, force: bool = False) -> FetchResult:
    pid = parse_url(url)
    saved = find_saved(root, pid.code)
    if len(saved) > 1:
        found = ", ".join(str(d) for d in saved)
        raise FetchError(f"{pid.code} is saved in more than one place ({found}). Merge them by hand.")

    if saved and not force and html_file is None:
        # Already have it: no need to download the page, only check whether it got rated.
        folder = saved[0]
        meta = fetch_metadata(pid)
        rating = meta.get("rating") if meta else None
        if rating and folder.parent.name != str(rating):
            dest = root / str(rating) / folder.name
            move_problem(folder, dest)
            set_rating(dest / "statement.md", rating)
            return FetchResult(pid.code, saved_title(dest), rating, dest, FetchStatus.MOVED, folder)
        current = int(folder.parent.name) if folder.parent.name.isdigit() else None
        return FetchResult(pid.code, saved_title(folder), current, folder, FetchStatus.EXISTING)

    html = html_file.read_text(encoding="utf-8", errors="replace") if html_file else fetch_page(pid)
    meta = fetch_metadata(pid)
    problem = parse_problem(html, pid, meta)
    if not problem.samples:
        raise FetchError("No sample tests found on the page.")
    folder, moved_from = write_problem(problem, root, force=True)
    status = FetchStatus.REFRESHED if saved else FetchStatus.NEW
    return FetchResult(pid.code, f"{pid.code}. {problem.name}", problem.rating, folder, status,
                       moved_from, len(problem.samples))
