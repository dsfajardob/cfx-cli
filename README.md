# Codeforces CLI (`cf`)

A small command-line tool for practicing Codeforces problems locally:

- **`cf fetch <url>`** downloads a problem and saves its statement as Markdown, plus its sample input and expected output.
- **`cf test [solution]`** runs your solution on every sample and checks its output against the expected one.
- **`cf rerate`** moves problems out of `unrated/` once Codeforces has given them a rating.

```
$ uv run cf fetch https://codeforces.com/problemset/problem/4/A
Saved 4A. Watermelon (rating 800, 1 sample(s))
  -> 800/4A_Watermelon

$ cd 800/4A_Watermelon && uv run cf test
Testing /…/800/4A_Watermelon/main.py
[OK] input  (20 ms)

1/1 passed
```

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
uv sync              # creates .venv and installs the `cf` command into it
uv run cf --help
```

Run every command through `uv run cf …`. It works from any folder inside the repo, including a problem folder. If you'd rather type plain `cf`, activate the environment first with `source .venv/bin/activate`.

## Project layout

```
.
├── pyproject.toml        # uv project + `cf` entry point
├── uv.lock
├── .python-version
├── cli/
│   ├── main.py           # argument parsing, output formatting
│   ├── fetch.py          # URL parsing, Codeforces API, HTML → Markdown, file writing
│   ├── runner.py         # compiling/running solutions, comparing output
│   └── rerate.py         # moving problems out of unrated/ once they are rated
└── <rating>/             # created by `cf fetch`
    └── <id>_<Name>/
        ├── statement.md
        ├── input.txt
        ├── expected_output.txt
        └── main.py       # ← you write this
```

---

## `cf fetch`: download a problem

```bash
uv run cf fetch <url> [--root DIR] [--html FILE] [--force]
```

Accepted URL forms:

```
https://codeforces.com/problemset/problem/4/A
https://codeforces.com/contest/1950/problem/B
https://codeforces.com/gym/100001/problem/A
```

The problem goes into `<rating>/<contestId><index>_<Name>/`, relative to the current directory unless you pass `--root`:

| File | Contents |
|------|----------|
| `statement.md` | Title, URL, rating, tags, time and memory limits, statement, input and output spec, examples, notes. Formulas keep their LaTeX as `$…$`. |
| `input.txt` | Sample input |
| `expected_output.txt` | Sample output |

When a problem has **more than one sample**, the files are numbered: `input_1.txt` / `expected_output_1.txt`, `input_2.txt` / `expected_output_2.txt`, …

The **rating folder** is the problem's difficulty, e.g. `800` or `1500`. It comes from the official Codeforces API. Gym problems and problems without a rating go under `unrated/`.

Codeforces rates a contest's problems only **a few days after the contest ends**, so a problem from a recent round goes under `unrated/` at first. Once it has a rating, either run `cf fetch` on it again or run [`cf rerate`](#cf-rerate-move-problems-once-they-are-rated). Both move the whole folder to the right rating folder.

**Moving automatically.** If the problem is already saved under a different rating folder, typically `unrated/`, `cf fetch` moves the whole folder to the new one, **your solution files included**, and rewrites `statement.md` and the samples. You don't need `--force` for this. An `unrated/` folder left empty is deleted.

```
$ uv run cf fetch https://codeforces.com/problemset/problem/2297/F
Moved unrated/2297F_Left_Right_Right_Left -> 2800/2297F_Left_Right_Right_Left (rating is now 2800)
Saved 2297F. Left Right, Right Left... (rating 2800, 1 sample(s))
```

(2800 is only an example; the actual rating is whatever Codeforces assigns.)

| Option | Meaning |
|--------|---------|
| `--root DIR` | Create the `<rating>/…` folders under `DIR` instead of the current directory. |
| `--html FILE` | Read a saved copy of the problem page instead of downloading it (see [Troubleshooting](#troubleshooting)). |
| `--force` | Overwrite an existing `statement.md` and sample files. Solution files are never touched. |

## `cf rerate`: move problems once they are rated

```bash
uv run cf rerate [--root DIR] [--dry-run]
```

Checks every problem under `unrated/` against the Codeforces API in a single request. Each problem that now has a rating moves to `<rating>/`, solution files included, and the rating line in its `statement.md` is updated. Nothing is downloaded again, so your own changes to `statement.md` and the sample files stay as they are.

```
$ uv run cf rerate
kept   unrated/2297F_Left_Right_Right_Left (not rated yet)
moved  unrated/2A_Winner -> 1500/2A_Winner
moved  unrated/4A_Watermelon -> 800/4A_Watermelon

2/3 moved
```

| Option | Meaning |
|--------|---------|
| `--root DIR` | The folder that holds `unrated/` (default: current directory). |
| `--dry-run` | Only show what would be moved. |

A problem stays where it is, with the reason shown, if Codeforces hasn't rated it yet, if it is a gym problem (gym problems never get a rating), or if the destination folder already exists. It's safe to run at any time, for example once a week.

## `cf test`: check a solution

```bash
uv run cf test [target] [--timeout SECONDS] [-v]
```

`target` can be:

- **omitted**: use `main.py` in the current folder (or `main.<ext>` if there is no `main.py`)
- **a folder**: same rule, inside that folder
- **a file**: any name works, e.g. `brute.py`, `fast.cpp`, `Main.java`

The samples are taken from the solution's own folder. Each `input*.txt` is paired with the `expected_output*.txt` that has the same suffix. You can add your own test cases the same way, e.g. `input_edge.txt` with `expected_output_edge.txt`.

| Option | Meaning |
|--------|---------|
| `--timeout SECONDS` | Time limit for each test (default `5`). |
| `-v`, `--verbose` | Show input, expected output and actual output for passing tests too. |

### Verdicts

| Verdict | Meaning |
|---------|---------|
| `OK`  | Output matches the expected output. |
| `WA`  | Wrong answer: the program finished but its output differs. |
| `RE`  | Runtime error: the program exited with a non-zero code (e.g. an uncaught exception). |
| `TLE` | Time limit exceeded: the program ran longer than `--timeout`. |

When a test fails, the CLI prints its input, the expected output, what your program printed, and any error output.

**Exit codes:** `0` means every test passed, `1` means at least one failed, `2` means a usage error (bad URL, missing file, compilation error, …). You can use the exit code in scripts, e.g. `uv run cf test && git commit -am "solve 4A"`.

### How output is compared

The output is compared **token by token**, so extra spaces, tabs, blank lines and a missing final newline don't matter. These do:

- letter case (`YES` ≠ `yes`), even on problems that accept any case
- the exact form of numbers (`0.5` ≠ `0.50`); there is no floating-point tolerance
- which answer you print, on problems that accept several correct answers

In those cases a `WA` may still be a correct answer. Compare the output yourself or submit it.

---

## Solution interface (how `cf test` calls your program)

`cf test` treats your solution as a black box that **reads standard input and writes standard output**, the same way the Codeforces judge does. Your program must follow these rules:

1. **Read the input from stdin.** The contents of `input.txt` are piped into your program. Don't open `input.txt` yourself and don't hard-code paths.
2. **Write the answer to stdout.** Only stdout is compared.
3. **Send debugging output to stderr.** It is shown when a test fails but never compared, so leftover debug prints won't cause a `WA`.
4. **Exit with code 0.** Any other exit code is reported as `RE`.
5. **Don't wait for interactive input or print prompts.** Writing `input("Enter n: ")` puts `Enter n: ` on stdout and gives a `WA`.

In other words, `cf test` runs the equivalent of:

```bash
<run your program> < input.txt > actual.txt     # working directory = the problem folder
# then compares actual.txt with expected_output.txt, token by token
```

The exact command used for each language:

| Extension | Build step | Run command |
|-----------|-----------|-------------|
| `.py`   | none | `<project python> main.py` |
| `.js`   | none | `node main.js` |
| `.cpp`  | `g++ -std=c++17 -O2 -o .cf_build/main main.cpp` | `.cf_build/main` |
| `.c`    | `gcc -std=c11 -O2 -o .cf_build/main main.c` | `.cf_build/main` |
| `.java` | `javac -d .cf_build Main.java` | `java -cp .cf_build Main` |

> **Java:** the class that holds `main` must have the same name as the file (`Main.java` → `class Main`).

Programs are compiled into `.cf_build/` inside the problem folder. Git ignores that folder.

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
uv run cf fetch https://codeforces.com/contest/1950/problem/B
cd 800/1950B_Upscaling
$EDITOR statement.md main.py         # read the problem, write the solution
uv run cf test                       # iterate until everything is OK
uv run cf test brute.py              # compare against a brute-force version
cd ../.. && uv run cf rerate         # now and then: file recent problems under their rating
```

## Troubleshooting

**`Could not download the problem page (HTTP 403)`**: Codeforces sometimes puts automated requests behind a Cloudflare check. Save the page from your browser instead:

1. Open the problem URL in your browser.
2. Save the page (<kbd>Cmd</kbd>+<kbd>S</kbd> → *Webpage, HTML Only*), e.g. as `page.html`.
3. Run `uv run cf fetch <url> --html page.html`.

The rating and tags still come from the official API.

**`already exists. Use --force`**: the problem was fetched before. Add `--force` to fetch the statement and samples again. Your solution files are left alone.

**`is saved in more than one place`**: the same problem exists in two rating folders, e.g. after copying a folder by hand. `cf fetch` doesn't pick one for you. Merge your solutions into a single folder, delete the other, and run it again.

**`No main.py found`**: run the command inside the problem folder, or pass the solution file directly: `uv run cf test path/to/sol.cpp`.

**`Compilation failed`**: the compiler's errors are printed. On macOS, check the `<bits/stdc++.h>` note above.

**`Don't know how to run …`**: only the extensions listed in [Requirements](#requirements) are supported. Adding one means a new branch in `build_command` in `cli/runner.py`.

## Extending the CLI

- **New language:** add a branch to `build_command()` in `cli/runner.py` that returns the command to run, and compile first if the language needs it.
- **Different comparison rules** (case-insensitive, float tolerance, …): change `outputs_match()` in `cli/runner.py`.
- **Different folder or file naming:** see `write_problem()` and `sample_filenames()` in `cli/fetch.py`.
