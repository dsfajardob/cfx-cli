# Codeforces CLI (`cfx`)

A small command-line tool for practicing Codeforces problems locally:

- **`cfx fetch <url>`** downloads a problem and saves its statement as Markdown, plus its sample input and expected output. It also becomes the **current problem**.
- **`cfx list`** shows every problem you've fetched, with its solution files and last test result.
- **`cfx test [solution]`** runs your solution on every sample and every custom test, and checks its output against the expected one.
- **`cfx addtest <name>`** adds your own test case next to the samples.
- **`cfx rerate`** moves problems out of `unrated/` once Codeforces has given them a rating.

```
$ uv run cfx fetch https://codeforces.com/problemset/problem/4/A
Saved 4A. Watermelon (rating 800, 1 sample(s)): 800/4A_Watermelon
Current problem: 4A. `uv run cfx test` and `uv run cfx addtest` now use it from any folder.

$ uv run cfx test
4A. Watermelon  ·  rating 800  ·  time limit 1 s
Solution: 800/4A_Watermelon/main.py (Python)  ·  current problem

[OK]  sample    25 ms

1/1 passed
```

You don't need to `cd` into the problem folder: commands use the [current problem](#the-current-problem), which is the last one you fetched.

See the [4A Watermelon walkthrough](#walkthrough-4a-watermelon) for a full example, including a bug the sample doesn't catch.

---

## Requirements

- [uv](https://docs.astral.sh/uv/) installs Python 3.12 and the dependencies (`beautifulsoup4`, `markdownify`) for you.
- You only need a compiler or runtime for the languages you write solutions in:

  | Extension         | Needs              |
  |-------------------|--------------------|
  | `.py`             | nothing extra (uses the project's Python) |
  | `.cpp` `.cc` `.cxx` | `g++`            |
  | `.c`              | `gcc`              |
  | `.java`           | `javac` and `java` |
  | `.js`             | `node`             |

## Setup

```bash
git clone <this repo> && cd codeforces
uv sync              # creates .venv and installs the `cfx` command into it
uv run cfx --help
```

Run every command through `uv run cfx …`. It works from any folder inside the repo, including a problem folder. Problems are always saved under the repo root, the nearest folder above you that has `pyproject.toml` or `.cfx_state.json`. If you'd rather type plain `cfx`, activate the environment first with `source .venv/bin/activate`.

## Project layout

```
.
├── pyproject.toml        # uv project + `cfx` entry point
├── uv.lock
├── .python-version
├── .cfx_state.json       # current problem + last test results (created by cfx, git-ignored)
├── cfx/
│   ├── main.py           # argument parsing, command output
│   ├── workspace.py      # repo root, current problem, `cfx list`, finding a command's problem
│   ├── fetch.py          # URL parsing, Codeforces API, HTML → Markdown, file writing
│   ├── runner.py         # finding tests, compiling/running solutions, comparing output
│   ├── report.py         # the `cfx test` output (verdicts, diffs, summary)
│   └── rerate.py         # moving problems out of unrated/ once they are rated
└── <rating>/             # created by `cfx fetch`
    └── <id>_<Name>/
        ├── statement.md
        ├── input.txt
        ├── expected_output.txt
        └── main.py       # ← you write this
```

---

## The current problem

Every `cfx fetch` makes the fetched problem the **current problem**. `cfx test` and `cfx addtest` then work on it from any folder in the repo, so there's no `cd`-ing into `800/4A_Watermelon/` and no long paths to type.

A command picks its problem using the first rule that applies:

| # | Rule | Example | Header note |
|---|------|---------|-------------|
| 1 | **You name it**: a problem code, a folder or a file path | `cfx test 4A`, `cfx addtest -p 4A …`, `cfx test 800/4A_Watermelon/brute.py` | none |
| 2 | **You're inside a problem folder** | `cd 800/4A_Watermelon && cfx test` | `this folder` |
| 3 | **Otherwise, the current problem** (last fetched) | `cfx test` from the repo root | `current problem` |

The `cfx test` header shows which rule was used (`Solution: 800/4A_Watermelon/main.py (Python)  ·  current problem`), so you always know what ran.

- **Switch back to an older problem:** fetch it again. `cfx fetch` on a problem you already have downloads nothing; it only makes that problem current again (and moves it if it has since been rated).
- **Test another file of the current problem:** give its name. `cfx test brute.py` runs `brute.py` in the current problem's folder. Add `-p 12A` to pick another problem's file.
- **Where it's stored:** `.cfx_state.json` in the repo root. Git ignores it, since it's personal state. Deleting it is harmless: you only lose the current problem and the last-test column of `cfx list`.

## `cfx list`: see what you've fetched

```bash
uv run cfx list [--root DIR]
```

```
$ uv run cfx list
   problem  name                        rating  solution           tests        last test
   4A       Watermelon                     800  main.py            5 (4 yours)  4/5 passed
*  12A      Super Agent                    800  brute.py, main.py  4 (2 yours)  4/4 passed
   2297F    Left Right, Right Left...  unrated  -                  1            not run

3 problem(s), 1 passing all their tests
* current problem: 12A (800/12A_Super_Agent), used when you don't name one
```

Problems are sorted by rating (unrated last), then by code. `*` marks the current problem.

| Column | Meaning |
|--------|---------|
| `solution` | Solution files in the folder (`.py`, `.cpp`, `.c`, `.java`, `.js`); `-` if you haven't started. |
| `tests` | Number of tests; `(N yours)` counts the ones you added with `cfx addtest`. |
| `last test` | Result of the last full `cfx test` run. It shows `main.*` if that was tested, otherwise the most recently tested file, named in brackets. Green means all passed, red means some failed. Yellow **`outdated: re-run`** means the solution or the tests changed after that run. `not run` means it was never tested. |

`cfx test --only NAME` runs only part of the tests, so it doesn't update `last test`.

## `cfx fetch`: download a problem

```bash
uv run cfx fetch <url> [--root DIR] [--html FILE] [--force]
```

Accepted URL forms:

```
https://codeforces.com/problemset/problem/4/A
https://codeforces.com/contest/1950/problem/B
https://codeforces.com/gym/100001/problem/A
```

The problem goes into `<rating>/<contestId><index>_<Name>/` under the repo root (or `--root DIR`), wherever you run the command from. It then becomes the [current problem](#the-current-problem).

| File | Contents |
|------|----------|
| `statement.md` | Title, URL, rating, tags, time and memory limits, statement, input and output spec, examples, notes. Formulas keep their LaTeX as `$…$`. |
| `input.txt` | Sample input |
| `expected_output.txt` | Sample output |

When a problem has **more than one sample**, the files are numbered: `input_1.txt` / `expected_output_1.txt`, `input_2.txt` / `expected_output_2.txt`, …

The **rating folder** is the problem's difficulty, e.g. `800` or `1500`. It comes from the official Codeforces API. Gym problems and problems without a rating go under `unrated/`.

Codeforces rates a contest's problems only **a few days after the contest ends**, so a problem from a recent round goes under `unrated/` at first. Once it has a rating, either run `cfx fetch` on it again or run [`cfx rerate`](#cfx-rerate-move-problems-once-they-are-rated). Both move the whole folder to the right rating folder.

**Fetching a problem you already have** downloads nothing; it only makes the problem current again. There's one exception: if Codeforces has rated it since, typically while it sat in `unrated/`, `cfx fetch` moves the whole folder to the new rating folder, **your solution files included**, and updates the rating in `statement.md`. An `unrated/` folder left empty is deleted.

```
$ uv run cfx fetch https://codeforces.com/problemset/problem/4/A
4A. Watermelon is already saved (rating 800): 800/4A_Watermelon
Nothing downloaded. Use --force to download the statement and samples again.
Current problem: 4A. `uv run cfx test` and `uv run cfx addtest` now use it from any folder.

$ uv run cfx fetch https://codeforces.com/problemset/problem/2297/F
2297F. Left Right, Right Left... now has a rating: moved unrated/2297F_Left_Right_Right_Left -> 2800/2297F_Left_Right_Right_Left
Current problem: 2297F. `uv run cfx test` and `uv run cfx addtest` now use it from any folder.
```

(2800 is only an example; the actual rating is whatever Codeforces assigns.)

| Option | Meaning |
|--------|---------|
| `--root DIR` | Create the `<rating>/…` folders under `DIR` instead of the repo root. |
| `--html FILE` | Read a saved copy of the problem page instead of downloading it (see [Troubleshooting](#troubleshooting)). |
| `--force` | Download again even if the problem is already saved, overwriting `statement.md` and the sample files. Solution files and your own tests are never touched. |

## `cfx rerate`: move problems once they are rated

```bash
uv run cfx rerate [--root DIR] [--dry-run]
```

Checks every problem under `unrated/` against the Codeforces API in a single request. Each problem that now has a rating moves to `<rating>/`, solution files included, and the rating line in its `statement.md` is updated. Nothing is downloaded again, so your own changes to `statement.md` and the sample files stay as they are.

```
$ uv run cfx rerate
kept   unrated/2297F_Left_Right_Right_Left (not rated yet)
moved  unrated/2A_Winner -> 1500/2A_Winner
moved  unrated/4A_Watermelon -> 800/4A_Watermelon

2/3 moved
```

| Option | Meaning |
|--------|---------|
| `--root DIR` | The folder that holds `unrated/` (default: the repo root). |
| `--dry-run` | Only show what would be moved. |

A problem stays where it is, with the reason shown, if Codeforces hasn't rated it yet, if it is a gym problem (gym problems never get a rating), or if the destination folder already exists. It's safe to run at any time, for example once a week.

## `cfx test`: check a solution

```bash
uv run cfx test [target] [-p CODE] [--only NAME] [--timeout SECONDS] [-v]
```

With no target, it tests `main.py` of the [current problem](#the-current-problem), or of the problem folder you're in.

### Walkthrough: 4A Watermelon

[4A Watermelon](https://codeforces.com/problemset/problem/4/A) asks whether a watermelon weighing `w` kilos can be split into two parts, each with an even, positive weight. After `uv run cfx fetch https://codeforces.com/problemset/problem/4/A`, the folder `800/4A_Watermelon/` holds the statement and the one sample (`8` → `YES`), and 4A is the current problem. Write a first attempt in `800/4A_Watermelon/main.py`:

```python
w = int(input())
print("YES" if w % 2 == 0 else "NO")
```

Run `cfx test`. There's no need to `cd`, because 4A is the current problem:

```
$ uv run cfx test
4A. Watermelon  ·  rating 800  ·  time limit 1 s
Solution: 800/4A_Watermelon/main.py (Python)  ·  current problem

[OK]  sample    25 ms

1/1 passed
Samples only cover a few cases: add your own with `uv run cfx addtest <name>` (paste the input, Ctrl-D, then the expected output, Ctrl-D).
```

The header shows the problem, its rating, the **time limit read from `statement.md`**, and which solution ran and why (`current problem`). Each test prints a verdict and how long it took.

The sample passes, but the solution is wrong: for `w = 2`, the only split is `1 + 1`, so the answer is `NO`. Add that case as a custom test with [`cfx addtest`](#cfx-addtest-add-your-own-test-cases), plus a few more edge cases:

```
$ uv run cfx addtest w_2 -i 2 -e NO
Added test 'w_2' to 4A (current problem, 800/4A_Watermelon)
  input_w_2.txt (1 line)
    2
  expected_output_w_2.txt (1 line)
    NO
Run it: uv run cfx test --only w_2   (or all tests: uv run cfx test)
$ uv run cfx addtest w_1 -i 1 -e NO
$ uv run cfx addtest odd -i 7 -e NO
$ uv run cfx addtest w_100 -i 100 -e YES
```

Run the tests again. The failing case shows its input and a side-by-side comparison of the expected output and yours:

```
$ uv run cfx test
4A. Watermelon  ·  rating 800  ·  time limit 1 s
Solution: 800/4A_Watermelon/main.py (Python)  ·  current problem

[OK]  sample    25 ms
[OK]  odd       20 ms  custom
[OK]  w_1       19 ms  custom
[WA]  w_2       18 ms  custom
      input:
        2
      line  expected   got
         1  NO         YES  <- differs

[OK]  w_100     18 ms  custom

4/5 passed  ·  failed: w_2 (WA)
```

Fix the code (`w > 2 and w % 2 == 0`) and re-run until everything passes. To re-run only the case you're fixing, use `uv run cfx test --only w_2`. If you've fetched another problem in the meantime, name this one: `uv run cfx test 4A`.

### Walkthrough: 12A Super Agent (multi-line input)

[12A Super Agent](https://codeforces.com/problemset/problem/12/A) gives a 3×3 keypad as **three lines** of `X` (pressed) and `.` (not pressed). Print `YES` if the pattern is symmetric about the central button, otherwise `NO`. Here's the same workflow with multi-line input.

**1. Fetch the problem.** It has two samples, so the files are numbered:

```
$ uv run cfx fetch https://codeforces.com/problemset/problem/12/A
Saved 12A. Super Agent (rating 800, 2 sample(s)): 800/12A_Super_Agent
Current problem: 12A. `uv run cfx test` and `uv run cfx addtest` now use it from any folder.

$ ls 800/12A_Super_Agent
expected_output_1.txt  expected_output_2.txt  input_1.txt  input_2.txt  statement.md

$ cat 800/12A_Super_Agent/input_1.txt
XX.
...
.XX
```

Each grid row is its own line, exactly as on the page.

**2. Write a first attempt** in `800/12A_Super_Agent/main.py`. The program reads three lines from stdin, one `input()` call per row. This version only checks that the top row is the bottom row reversed:

```python
g = [input() for _ in range(3)]   # read the 3 rows of the grid
print("YES" if g[0] == g[2][::-1] else "NO")
```

**3. Run the samples.** 12A is now the current problem, so a bare `cfx test` picks it. Both samples pass:

```
$ uv run cfx test
12A. Super Agent  ·  rating 800  ·  time limit 2 s
Solution: 800/12A_Super_Agent/main.py (Python)  ·  current problem

[OK]  sample 1    21 ms
[OK]  sample 2    22 ms

2/2 passed
Samples only cover a few cases: add your own with `uv run cfx addtest <name>` (paste the input, Ctrl-D, then the expected output, Ctrl-D).
```

**4. Add the cases the samples miss.** The first attempt never looks at the middle row. A grid whose only `X` is on the left of the middle row isn't symmetric, so the answer must be `NO`. Run `cfx addtest` with just a name, and it asks for the test in **two steps**, each ended with **Ctrl-D**:

```
$ uv run cfx addtest middle_row
New test 'middle_row' for 12A, in 2 steps (Ctrl-C cancels, nothing is saved).

Step 1/2. Paste the INPUT, then press Enter and Ctrl-D:
...
X..
...
<Ctrl-D>
  got 3 lines of input

Step 2/2. Paste the EXPECTED OUTPUT, then press Enter and Ctrl-D:
NO
<Ctrl-D>
  got 1 line of expected output

Added test 'middle_row' to 12A (current problem, 800/12A_Super_Agent)
  input_middle_row.txt (3 lines)
    ...
    X..
    ...
  expected_output_middle_row.txt (1 line)
    NO
Run it: uv run cfx test --only middle_row   (or all tests: uv run cfx test)
```

1. **Step 1:** paste the input grid exactly as it should be fed to your program, then press **Enter** and **Ctrl-D**. Ctrl-D tells the terminal the input is finished, and the CLI confirms how many lines it got.
2. **Step 2:** paste the expected output, then press **Enter** and **Ctrl-D** again.
3. `cfx addtest` prints back both files it wrote, with their line counts, so you can check the grid went in as intended. **Ctrl-C** at any point cancels, and nothing is saved.

Because input and output are pasted separately, there's no separator line to get wrong. Any content is safe, including rows of dashes like `---` or `----`.

Add as many cases as you like the same way, e.g. `uv run cfx addtest all_x` with input `XXX` / `XXX` / `XXX` and expected output `YES`.

**5. Run everything again.** The new case catches the bug:

```
$ uv run cfx test
12A. Super Agent  ·  rating 800  ·  time limit 2 s
Solution: 800/12A_Super_Agent/main.py (Python)  ·  current problem

[OK]  sample 1      27 ms
[OK]  sample 2      21 ms
[OK]  all_x         19 ms  custom
[WA]  middle_row    19 ms  custom
      input:
        ...
        X..
        ...
      line  expected   got
         1  NO         YES  <- differs

3/4 passed  ·  failed: middle_row (WA)
```

**6. Fix and confirm.** Central symmetry means that cell `(i, j)` must equal cell `(2-i, 2-j)` for **every** cell:

```python
g = [input() for _ in range(3)]
print("YES" if all(g[i][j] == g[2 - i][2 - j] for i in range(3) for j in range(3)) else "NO")
```

```
$ uv run cfx test
…
[OK]  sample 1      22 ms
[OK]  sample 2      21 ms
[OK]  all_x         20 ms  custom
[OK]  middle_row    18 ms  custom

4/4 passed
```

The folder now holds the samples plus your own cases (`input_middle_row.txt`, `expected_output_middle_row.txt`, …). They stay there, and every later `cfx test` runs them.

### Target and options

`target` can be:

| Target | Runs |
|--------|------|
| *(omitted)* | `main.py` (or `main.<ext>`) of the problem folder you're in, else of the [current problem](#the-current-problem) |
| a problem code: `4A`, `12a` | `main.py` of that problem, from anywhere |
| a folder: `800/4A_Watermelon` | `main.py` in that folder |
| a file path: `800/4A_Watermelon/fast.cpp` | that file |
| a file name: `brute.py` | that file in the problem chosen as for *(omitted)*, or with `-p` |

| Option | Meaning |
|--------|---------|
| `-p CODE`, `--problem CODE` | The problem a file name belongs to, e.g. `uv run cfx test brute.py -p 4A`. |
| `--only NAME` | Run a single test: `sample`, `sample 2` (quote names with spaces), or a custom test name such as `w_2`. |
| `--timeout SECONDS` | Override the time limit. By default it's the problem's limit from `statement.md`, or `5` s if the statement has none. The header shows `(--timeout)` or `(default)` when the limit doesn't come from the statement. |
| `-v`, `--verbose` | Also show the input and your output for passing tests. |

### Which tests run

Tests are taken from the solution's own folder. Each `input<suffix>.txt` is paired with `expected_output<suffix>.txt`:

| Files | Shown as | Origin |
|-------|----------|--------|
| `input.txt` / `expected_output.txt` | `sample` | Codeforces (one sample) |
| `input_2.txt` / `expected_output_2.txt` | `sample 2` | Codeforces (several samples) |
| `input_w_2.txt` / `expected_output_w_2.txt` | `w_2` `custom` | You (`cfx addtest`, or created by hand) |

Samples run first, then custom tests.

### Verdicts and what each one shows

| Verdict | Meaning | Details printed |
|---------|---------|-----------------|
| `OK`  | Output matches. | Nothing (input and output with `-v`). |
| `WA`  | Wrong answer: the program finished in time but printed something else. | The input, and expected output next to yours, line by line. `<- differs` marks the lines that don't match. Long outputs start just before the first difference, and missing or extra lines are pointed out. |
| `RE`  | Runtime error: the program exited with a non-zero code (e.g. an uncaught exception). | The input, the exit code and the end of the error output (the traceback in Python). |
| `TLE` | Time limit exceeded. | How long it took compared with the limit. If it finished, whether the output was right anyway. Anything it printed. |

A slow solution is allowed to run up to about twice the limit, so you can see *how* slow it is, before it's stopped. Your machine isn't the judge, so treat times close to the limit as a warning rather than a precise verdict. Python startup alone takes about 20 ms.

Anything your program writes to **stderr** is shown under a failing test but never compared. You can leave debug prints there.

**Exit codes:** `0` means every test passed, `1` means at least one failed, `2` means a usage error (bad URL, missing file, compilation error, …). You can use the exit code in scripts, e.g. `uv run cfx test && git commit -am "solve 4A"`.

### How output is compared

The output is compared **token by token**, so extra spaces, tabs, blank lines and a missing final newline don't matter. These do:

- letter case (`YES` ≠ `yes`), even on problems that accept any case
- the exact form of numbers (`0.5` ≠ `0.50`); there is no floating-point tolerance
- which answer you print, on problems that accept several correct answers

In those cases a `WA` may still be a correct answer. Compare the output yourself or submit it.

## `cfx addtest`: add your own test cases

```bash
uv run cfx addtest NAME [-i TEXT | -I FILE] [-e TEXT | -E FILE] [-p CODE] [--force]
```

Creates `input_NAME.txt` and `expected_output_NAME.txt` and prints both files back so you can check them. From then on, `cfx test` runs the new case together with the samples.

The test goes into the problem folder you're in, or else the [current problem](#the-current-problem). To add it somewhere else, use `-p` with a code or a folder: `uv run cfx addtest w_2 -p 4A -i 2 -e NO`. The first line of the output always says which problem got the test, e.g. `Added test 'w_2' to 4A (current problem, 800/4A_Watermelon)`.

There are three ways to give the input and the expected output:

| Situation | Command |
|-----------|---------|
| **One-line input and output** | `uv run cfx addtest w_2 -i 2 -e NO` |
| **Multi-line, pasted** | `uv run cfx addtest middle_row`, then follow the **2 steps**: paste the input and press Enter + Ctrl-D, then paste the expected output and press Enter + Ctrl-D |
| **From files** (big inputs, generated data) | `uv run cfx addtest big -I input.txt -E output.txt` |

### Pasting in two steps

With no `-i`/`-e`/`-I`/`-E`, `cfx addtest` asks for the two parts one after the other:

```
Step 1/2. Paste the INPUT, then press Enter and Ctrl-D:
...
X..
...
<Ctrl-D>
  got 3 lines of input

Step 2/2. Paste the EXPECTED OUTPUT, then press Enter and Ctrl-D:
NO
<Ctrl-D>
  got 1 line of expected output
```

- **Ctrl-D ends each step.** Press it at the start of an empty line, which is why the prompt says "Enter and Ctrl-D". An extra blank line at the end is ignored.
- **Nothing to get wrong:** there's no separator line, so the data can contain anything, dashes included.
- **If a step is empty** (Ctrl-D right away), nothing is saved and you get an error.
- **Ctrl-C** cancels at any point, and nothing is saved.
- **Check the result:** the final output shows both files with their line counts.

### Mixing flags, files and pasting

Each part can come from a different place:

| Part | As text | From a file | Pasted / piped |
|------|---------|-------------|----------------|
| input | `-i '2\n3'` | `-I input.txt` | if neither is given |
| expected output | `-e YES` | `-E output.txt` | if neither is given |

- **When only one part is given as a flag,** the other is read from stdin. In a terminal that's a single paste step. You can also pipe it: `uv run cfx addtest big -e 42 < big_input.txt`.
- **When piping (no terminal), give at least one part as a flag.** A keyboard signal can't separate two parts in a pipe, so `cfx addtest` asks you to add `-e`/`-E` (or `-i`/`-I`) instead of guessing.
- **In `-i` and `-e` text,** `\n` starts a new line. For grids, pasting or `-I` is easier to read.

See the [12A Super Agent walkthrough](#walkthrough-12a-super-agent-multi-line-input) for a complete example.

### Naming and overwriting

- **Names** can use letters, digits, `_` and `-`, but can't be only digits, because those are reserved for the Codeforces samples (`input_2.txt`).
- An existing test is never overwritten unless you pass `--force`.
- For large inputs, generate them into files and use `-I`/`-E`, or write `input_<name>.txt` and `expected_output_<name>.txt` into the problem folder yourself. `cfx test` picks up any such pair.

---

## Solution interface (how `cfx test` calls your program)

`cfx test` treats your solution as a black box that **reads standard input and writes standard output**, the same way the Codeforces judge does. Your program must follow these rules:

1. **Read the input from stdin.** The contents of `input.txt` are piped into your program. Don't open `input.txt` yourself and don't hard-code paths.
2. **Write the answer to stdout.** Only stdout is compared.
3. **Send debugging output to stderr.** It is shown when a test fails but never compared, so leftover debug prints won't cause a `WA`.
4. **Exit with code 0.** Any other exit code is reported as `RE`.
5. **Don't wait for interactive input or print prompts.** Writing `input("Enter n: ")` puts `Enter n: ` on stdout and gives a `WA`.

In other words, `cfx test` runs the equivalent of:

```bash
<run your program> < input.txt > actual.txt     # working directory = the problem folder
# then compares actual.txt with expected_output.txt, token by token
```

The exact command used for each language:

| Extension | Build step | Run command |
|-----------|-----------|-------------|
| `.py`   | none | `<project python> main.py` |
| `.js`   | none | `node main.js` |
| `.cpp`  | `g++ -std=c++17 -O2 -o .cfx_build/main main.cpp` | `.cfx_build/main` |
| `.c`    | `gcc -std=c11 -O2 -o .cfx_build/main main.c` | `.cfx_build/main` |
| `.java` | `javac -d .cfx_build Main.java` | `java -cp .cfx_build Main` |

> **Java:** the class that holds `main` must have the same name as the file (`Main.java` → `class Main`).

Programs are compiled into `.cfx_build/` inside the problem folder. Git ignores that folder.

### Templates

Most modern problems start with `t`, the number of test cases, followed by the test cases. The templates below handle that pattern: put your logic in `solve`. For a problem with a single test case, call `solve` once instead of looping.

#### Python (`main.py`)

```python
import sys

input = sys.stdin.readline  # much faster than the built-in input() for big inputs


def solve() -> None:
    n = int(input())
    a = list(map(int, input().split()))
    # ... your logic ...
    print(sum(a))


def main() -> None:
    t = int(input())
    for _ in range(t):
        solve()


if __name__ == "__main__":
    main()
```

If the output is large, collect the answers and print them once with `sys.stdout.write("\n".join(out) + "\n")` instead of calling `print` thousands of times.

#### C++ (`main.cpp`)

```cpp
#include <iostream>
#include <numeric>
#include <vector>
using namespace std;

void solve() {
    int n;
    cin >> n;
    vector<long long> a(n);
    for (auto &x : a) cin >> x;
    // ... your logic ...
    cout << accumulate(a.begin(), a.end(), 0LL) << '\n';
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) solve();
    return 0;
}
```

> On macOS, `g++` is usually Apple Clang, which has no `<bits/stdc++.h>`. That is why the template includes each header it needs. If you'd rather use `<bits/stdc++.h>`, install GCC with `brew install gcc` and put its `g++-NN` first on your `PATH` as `g++`.

#### Java (`Main.java`)

```java
import java.io.*;
import java.util.*;

public class Main {
    public static void main(String[] args) throws IOException {
        BufferedReader br = new BufferedReader(new InputStreamReader(System.in));
        PrintWriter out = new PrintWriter(new BufferedWriter(new OutputStreamWriter(System.out)));
        int t = Integer.parseInt(br.readLine().trim());
        while (t-- > 0) {
            int n = Integer.parseInt(br.readLine().trim());
            StringTokenizer st = new StringTokenizer(br.readLine());
            long sum = 0;
            for (int i = 0; i < n; i++) sum += Long.parseLong(st.nextToken());
            // ... your logic ...
            out.println(sum);
        }
        out.flush();
    }
}
```

#### JavaScript (`main.js`)

```javascript
const data = require("fs").readFileSync(0, "utf8").split(/\s+/).filter(Boolean);
let pos = 0;
const next = () => data[pos++];

const out = [];
let t = Number(next());
while (t--) {
  const n = Number(next());
  let sum = 0;
  for (let i = 0; i < n; i++) sum += Number(next());
  // ... your logic ...
  out.push(sum);
}
console.log(out.join("\n"));
```

#### C (`main.c`)

```c
#include <stdio.h>

int main(void) {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        long long sum = 0;
        for (int i = 0; i < n; i++) {
            long long x;
            scanf("%lld", &x);
            sum += x;
        }
        /* ... your logic ... */
        printf("%lld\n", sum);
    }
    return 0;
}
```

---

## Typical workflow

```bash
uv run cfx fetch https://codeforces.com/contest/1950/problem/B   # now the current problem
$EDITOR 800/1950B_Upscaling/statement.md 800/1950B_Upscaling/main.py
uv run cfx test                       # iterate until everything is OK
uv run cfx addtest edge               # step 1: paste input + Ctrl-D, step 2: expected output + Ctrl-D
uv run cfx test brute.py              # compare against a brute-force version
uv run cfx list                       # what you've fetched and how each one stands
uv run cfx fetch <older problem url>  # make an older problem current again (nothing is downloaded)
uv run cfx rerate                     # now and then: file recent problems under their rating
```

Everything runs from the repo root. You can still `cd` into a problem folder if you prefer: commands then use that problem instead of the current one.

## Troubleshooting

**`Could not download the problem page (HTTP 403)`**: Codeforces sometimes puts automated requests behind a Cloudflare check. Save the page from your browser instead:

1. Open the problem URL in your browser.
2. Save the page (<kbd>Cmd</kbd>+<kbd>S</kbd> → *Webpage, HTML Only*), e.g. as `page.html`.
3. Run `uv run cfx fetch <url> --html page.html`.

The rating and tags still come from the official API.

**`No problem selected`**: nothing has been fetched yet with this version of `cfx`, so there's no current problem, or `.cfx_state.json` was deleted. Fetch a problem (fetching one you already have only makes it current), `cd` into a problem folder, or name one: `uv run cfx test 4A`.

**`Problem 4A hasn't been fetched`**: the code doesn't match any saved problem. `uv run cfx list` shows what you have.

**`The current problem … is no longer in …`**: its folder was deleted or renamed by hand. Fetch it again, or pick another problem.

**`is saved in more than one place`**: the same problem exists in two rating folders, e.g. after copying a folder by hand. `cfx fetch` doesn't pick one for you. Merge your solutions into a single folder, delete the other, and run it again.

**`No solution in … yet`**: the problem folder has no `main.*` file. Create `main.py` (or `main.cpp`, …) there, or name the file: `uv run cfx test sol.cpp`.

**`Compilation failed`**: the compiler's errors are printed. On macOS, check the `<bits/stdc++.h>` note above.

**`Don't know how to run …`**: only the extensions listed in [Requirements](#requirements) are supported. Adding one means a new branch in `build_command` in `cfx/runner.py`.

## Extending the CLI

- **New language:** add a branch to `build_command()` in `cfx/runner.py` that returns the command to run, and compile first if the language needs it.
- **Different comparison rules** (case-insensitive, float tolerance, …): change `outputs_match()` in `cfx/runner.py`.
- **Different folder or file naming:** see `write_problem()` and `sample_filenames()` in `cfx/fetch.py`.
- **How a command picks its problem:** `resolve_problem()` and `resolve_test_target()` in `cfx/workspace.py`.
