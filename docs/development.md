# Development

[← Back to the README](../README.md)

Setting up an environment, the commands you will run every day, how the test
suite is built, and what continuous integration checks.

## Development setup

```bash
git clone https://github.com/AarontheGalaxy/fetchlark.git
cd fetchlark
uv python install 3.12
make install          # Windows: make install
```

`make install` creates the environment, installs every dependency and installs
the pre-commit hooks.

## The make targets

**This is the recommended workflow.** Every task has a target, and `make check`
runs exactly what continuous integration runs, in the same order — so a green
`make check` means a green pipeline. Windows users run `make <target>` too:
`make.bat` in the repository root takes the same arguments.

| Target | What it does | Underlying command |
|---|---|---|
| `make install` | Create the environment, install dependencies and hooks | `uv sync --dev` + `pre-commit install` |
| `make run` | Start the graphical interface | `uv run python -m fetchlark` |
| `make cli` | Show the command-line help | `uv run fetchlark --help` |
| `make test` | Run the test suite | `uv run pytest` |
| `make cov` | Run the suite with a coverage report and the 80% floor | `uv run pytest --cov …` |
| `make lint` | Lint and check formatting | `uv run ruff check .` + `ruff format --check .` |
| `make typecheck` | Type check in strict mode | `uv run mypy` |
| `make audit` | Audit the locked dependencies for known vulnerabilities | `uv export …` + `uvx pip-audit` |
| `make check` | **Everything CI runs, in CI's order** | `lint` → `typecheck` → `cov` → `audit` |
| `make clean` | Remove caches, coverage output and build artefacts | — |
| `make help` | List the targets | — |

`make audit` is the only target that needs network access; the test suite
itself never touches the network.

Run `make check` before opening a pull request. The underlying commands are
listed above if you would rather run them directly:

```bash
uv run python -m fetchlark          # run the graphical interface
uv run fetchlark --help             # run the command-line interface
uv run pytest                       # run the tests
uv run pytest --cov --cov-report=term-missing   # run them with coverage
uv run ruff check .                 # lint
uv run ruff format .                # format (use --check in CI)
uv run mypy                         # type check, strict mode
uv run pre-commit run --all-files   # everything the hooks check
```

A passing run looks like this — the counts grow with the code base, so read
the shape of each line rather than the numbers:

```
$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
<N> files already formatted

$ uv run mypy
Success: no issues found in <N> source files

$ uv run pytest
........................................................................ [ 51%]
....................................................................     [100%]
<N> passed in 1.45s
```

Every line must be present: `All checks passed!` from ruff, `already
formatted` with no reformatting, `Success: no issues found` from mypy, and a
pytest summary with no `failed` and no `error`. With coverage, the run ends
with a `TOTAL` row and `Required test coverage of 80% reached.`

Coverage is measured on `core/` and `config/` — the layers that are supposed
to be testable headlessly. (`storage/` joins them when the history module
lands.) The floor enforced in CI is 80%, and the suite currently sits well
above it.

On a headless machine, or over SSH, set `QT_QPA_PLATFORM=offscreen` before
running the tests.

---

## Regenerating the screenshots

The files under `docs/screenshots/` are captures of the running application
with a placeholder item loaded. To refresh them after a UI change:

```bash
uv run python -m fetchlark                # start the application
# capture the window with your platform's screenshot tool:
#   Linux:   gnome-screenshot -w -f docs/screenshots/main-window.png
#   macOS:   screencapture -iW docs/screenshots/main-window.png
#   Windows: use Snip & Sketch (Win+Shift+S) and save to the same path
```

Keep the four file names (`main-window`, `format-selection`, `queue-progress`,
`settings-dialog`) unchanged so that the README table keeps working, and use a
placeholder or openly licensed item in any capture — do not screenshot a
commercial media page.

## Testing

Property-based tests use [hypothesis](https://hypothesis.readthedocs.io/), a
dev dependency. `tests/test_paths.py` generates hostile file names — traversal
sequences, separators, Windows device names, trailing dots and spaces, all four
Unicode normalisation forms, and lengths either side of the truncation boundary
— and asserts that the sanitiser and the containment check hold for every one
of them. Both of the bugs those properties found on the first run (a `//` root
surviving sanitising, and a NUL byte crashing path resolution) are now covered
by named cases as well.

> **[tests/README.md](../tests/README.md) is the full guide to the suite**: the
> no-network rule and how it is enforced, both yt-dlp doubles and when to use
> each, the shared fixtures table, where test-specific fixtures belong, and a
> worked example of adding a test for a new core function. What follows is the
> summary.

### Philosophy

Three rules, in order of importance:

1. **No network access, ever.** An autouse fixture in `conftest.py` replaces
   `socket.socket` and `socket.create_connection` with a stub that raises, so a
   test that tries to reach a host fails loudly instead of quietly depending on
   the internet. The suite is fully deterministic and runs in under a second.
2. **Test the core, not the toolkit.** The valuable tests exercise `core/`,
   `config/` and `storage/` with plain function calls. Widget tests exist, but
   they check wiring — that a signal carries the right value — not painting.
3. **Test at the boundary you own.** Fetchlark does not test yt-dlp. It tests
   the options handed to yt-dlp, and the translation of what yt-dlp returns.

### How yt-dlp is mocked

`YoutubeDL` is replaced with a double in the module under test, not globally,
so the substitution is visible in the test that relies on it.

- **`FakeYoutubeDL`** (in `conftest.py`) is a context manager recording the
  options it was constructed with and every `extract_info` call. Class
  attributes `payload` and `error` decide what a call returns or raises. The
  `fake_ydl` fixture patches `fetchlark.core.extractor.YoutubeDL` with a fresh
  subclass, so tests never leak state into one another.
- **`FakeDownloadYoutubeDL`** extends it with an `events` list. Each entry is
  passed to every registered progress hook before the call returns, which means
  the real hook code runs — including the cancellation check — without a byte
  being transferred. The `fake_download_ydl` fixture patches
  `fetchlark.core.downloader.YoutubeDL`.
- **`SAMPLE_PAYLOAD`** is one realistic `extract_info` result: four formats,
  one of them a storyboard with no tracks, one audio-only, two video-only at
  different heights, one with `filesize` and one with only `filesize_approx`.
  Every awkward case the format code has to handle is present in that one
  fixture.

For the graphical tests, `run_download` itself is monkeypatched, so the queue,
the signals and the widgets are exercised without touching the engine.

### Fixture organisation

Everything shared lives in `tests/conftest.py`:

| Fixture | Scope | Purpose |
|---|---|---|
| `no_network` | autouse, function | Blocks socket creation |
| `fake_ydl` | function | Extraction double |
| `fake_download_ydl` | function | Download double with a scripted progress sequence |
| `tmp_log_dir` | function | Redirects the log directory into `tmp_path` |
| `qtbot` | function | From pytest-qt; owns widget lifetimes |

Test-specific fixtures stay in their own module — `task` in
`test_downloader.py`, `recorded_downloads` and `isolated_environment` in
`test_cli.py`.

### Writing a test for a new core function

Suppose you add a helper to `core/extractor.py`:

```python
def best_audio_extension(formats: Sequence[FormatOption]) -> str | None:
    """Return the container extension of the best audio-only option.

    Args:
        formats: The options offered for a media item.

    Returns:
        The extension, or ``None`` when no audio-only option exists.
    """
    for option in formats:
        if option.is_audio_only:
            return option.extension or None
    return None
```

The matching test goes in `tests/test_format_selection.py`:

```python
def test_best_audio_extension_prefers_the_audio_only_entry() -> None:
    assert best_audio_extension(FORMATS) == "m4a"


def test_best_audio_extension_returns_none_without_audio() -> None:
    video_only = (FormatOption(format_id="1", extension="mp4", vcodec="avc1"),)
    assert best_audio_extension(video_only) is None
```

Note what it does not do: no fixture, no mock, no network. `FORMATS` is derived
from `SAMPLE_PAYLOAD` at import time. If a new function needs a mock to be
tested, that is usually a sign it belongs closer to the yt-dlp boundary — or
that it should be split.

Run just that file while you work:

```bash
uv run pytest tests/test_format_selection.py -v
```

---

## Continuous integration

`.github/workflows/ci.yml` runs on every push to `main`, every pull request,
and on manual dispatch. Concurrent runs for the same branch are cancelled.

Four jobs run in parallel, and all four must pass:

| Job | Runs on | What it does |
|---|---|---|
| `lint` | ubuntu, 3.12 | `ruff check .` then `ruff format --check .` |
| `typecheck` | ubuntu, 3.12 | `mypy` in strict mode |
| `test` | ubuntu + windows × 3.12 + 3.13 | `pytest` with coverage and the 80% floor; uploads `coverage.xml` as an artifact per matrix cell |
| `audit` | ubuntu, 3.12 | exports the locked dependencies and runs `pip-audit --strict` against them |

Every job that installs dependencies caches the uv environment, keyed on the
hash of `uv.lock`. `fail-fast` is off in the test matrix, so one failing
combination does not hide the others. `QT_QPA_PLATFORM=offscreen` is set for
the whole workflow so widget tests run without a display, and the Linux test
job installs the Qt system libraries (`libegl1`, `libxkbcommon-x11-0`, the
`libxcb-*` set) that the platform plugin loads at run time.

Coverage reports are downloadable from the run's **Artifacts** section, named
`coverage-<os>-py<version>`, and kept for 14 days.

To reproduce a failure locally, run the one command that mirrors the whole
pipeline:

```bash
make check
```

To reproduce a failure specific to one interpreter:

```bash
uv sync --dev --python 3.13 && uv run --python 3.13 pytest
```

Failures that appear only on Windows are almost always path handling — a
hard-coded `/`, or a `Path` compared against a string. Failures that appear
only on Linux CI are almost always a missing Qt system library or a forgotten
`QT_QPA_PLATFORM=offscreen`.
