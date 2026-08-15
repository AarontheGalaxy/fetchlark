# Fetchlark

A graphical and command-line front end for the yt-dlp media library.

[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![CI](https://github.com/AarontheGalaxy/fetchlark/actions/workflows/ci.yml/badge.svg)](https://github.com/AarontheGalaxy/fetchlark/actions/workflows/ci.yml)

---

## Documentation

| Page | What it covers |
|---|---|
| [docs/cli.md](docs/cli.md) | Full command-line reference: every flag, exit codes, worked examples |
| [docs/configuration.md](docs/configuration.md) | Settings file, precedence order, and the file name template syntax |
| [docs/architecture.md](docs/architecture.md) | Layer diagram, module responsibilities, the address-to-file trace, threading model, project layout |
| [docs/development.md](docs/development.md) | Environment setup, day-to-day commands, testing approach, continuous integration |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptom, cause and fix for common problems, plus the FAQ |

---

## Overview

Fetchlark is a desktop application that puts a graphical interface and a
command-line interface on top of [yt-dlp](https://github.com/yt-dlp/yt-dlp),
the Python library that knows how to read media pages on over a thousand sites.
yt-dlp does all of the actual work: address recognition, stream enumeration and
transfer. Fetchlark contributes the parts a library deliberately leaves out — a
queue, a progress display, persisted settings, cancellation, and error messages
a person can act on.

The problem it solves is a narrow one. yt-dlp is excellent and its command line
is comprehensive, which also makes it hard to approach: the flags are numerous,
the output template syntax has to be learned, and there is no queue, no visible
progress across several items, and no memory of your preferences between runs.
Fetchlark keeps a small, well-defined subset of that surface, presents it in a
window, and stores the choices you make.

It is aimed at two audiences. The first is anyone who wants an ordinary desktop
application for downloading media they are entitled to download. The second —
and this is the honest primary audience — is developers reading the source. The
project exists as a portfolio piece: strictly layered architecture, a headless
core with no toolkit dependency, strict type checking, and a test suite that
performs no network access at all. If you are here to see how a Qt application
can be structured so that most of it is testable without a display, start with
[docs/architecture.md](docs/architecture.md).

To be explicit: **Fetchlark is a graphical and command-line front end for the
yt-dlp library.** It is not a downloader in its own right, it does not
implement any site-specific logic, and it does not modify or vendor yt-dlp's
extractors. When a site changes and extraction breaks, the fix belongs in
yt-dlp, and upgrading that dependency is the remedy.

---

## Screenshots

| | |
|---|---|
| ![Main window](docs/screenshots/main-window.png) | ![Format selection](docs/screenshots/format-selection.png) |
| Main window with the address bar and queue | Format list after reading an item |
| ![Queue progress](docs/screenshots/queue-progress.png) | ![Settings dialog](docs/screenshots/settings-dialog.png) |
| Live progress across several tasks | Destination, template and concurrency |

The files committed under `docs/screenshots/` are placeholders; see
[docs/development.md](docs/development.md#regenerating-the-screenshots)
for how to replace them.

---

## Features

| Feature | Status | Notes |
|---|---|---|
| Read metadata from an address (title, duration, publisher, thumbnail, formats) | Done | `core/extractor.py`; one yt-dlp call, no download |
| Format selection: resolution list plus an audio-only option | Done | Video-only streams are automatically paired with the best audio track |
| Download queue with a configurable concurrency limit | Done | 1–8 simultaneous downloads; `QThreadPool` in the interface, `ThreadPoolExecutor` on the command line |
| Live progress: percentage, transfer rate, remaining time, bytes | Done | Progress hooks marshalled to the main thread as Qt signals |
| Cancel a task | Done | Cooperative; stops at the next progress sample |
| Pause and resume a task | Done | Resume continues the existing `.part` file rather than restarting |
| Destination folder picker | Done | Stored in the settings file |
| Configurable file name template | Done | Validated with yt-dlp's own parser before it is accepted |
| Human-readable errors, full technical detail in the log | Done | Domain exceptions carry short messages; tracebacks go to the rotating log file |
| Command-line mode with the same capabilities | Done | See [docs/cli.md](docs/cli.md) |
| Playlist support with per-item selection | Planned | Only single items are handled today |
| Subtitle download with language selection | Planned | |
| History tab backed by SQLite | Planned | `storage/` exists but is empty |
| Light and dark theme | Planned | The system palette is used today |

---

## Requirements

- **Python 3.12 or newer.** 3.12 is the minimum; 3.13 is tested in CI.
- **FFmpeg on `PATH`.** It merges separate video and audio streams, produces
  audio-only files, and embeds metadata. Fetchlark detects it at start-up and
  refuses to download without it, rather than failing halfway through.
- **A desktop session** for the graphical interface. The command-line interface
  needs no display.

### Installing FFmpeg

**Linux, Debian and Ubuntu (apt):**

```bash
sudo apt update && sudo apt install -y ffmpeg
```

**Linux, Fedora and RHEL (dnf):**

```bash
sudo dnf install -y ffmpeg
```

**macOS (Homebrew):**

```bash
brew install ffmpeg
```

**Windows (winget):**

```powershell
winget install --id Gyan.FFmpeg -e
```

**Windows (manual):** download a release build from
<https://www.gyan.dev/ffmpeg/builds/>, extract it to `C:\ffmpeg`, then add the
`bin` directory to `PATH` for your account:

```powershell
[Environment]::SetEnvironmentVariable(
  "Path", $env:Path + ";C:\ffmpeg\bin", [EnvironmentVariableTarget]::User)
```

Open a new terminal afterwards; `PATH` changes do not apply to running shells.

### Verifying FFmpeg

Run the command for your platform and check the first line of output.

| Platform | Command | Expected output shape |
|---|---|---|
| Linux, macOS | `ffmpeg -version \| head -n 1` | `ffmpeg version 6.1.1 Copyright (c) 2000-2023 the FFmpeg developers` |
| Windows (PowerShell) | `ffmpeg -version \| Select-Object -First 1` | `ffmpeg version 7.0-essentials_build-www.gyan.dev ...` |

The exact version and build suffix will differ. What matters is that the
command is found and the line begins with `ffmpeg version`. If instead you see
`command not found` or `is not recognized as the name of a cmdlet`, FFmpeg is
not on `PATH`; see [docs/troubleshooting.md](docs/troubleshooting.md).

Also confirm your Python version:

```bash
python3 --version     # expected: Python 3.12.x or Python 3.13.x
```

---

## Installation

Three documented paths. Pick one; they are alternatives, not steps.

### (a) With uv (recommended)

[uv](https://docs.astral.sh/uv/) manages both the Python version and the
dependencies, so a mismatched system Python does not matter.

```bash
# 1. Install uv (skip if you already have it).
curl -LsSf https://astral.sh/uv/install.sh | sh        # Linux and macOS
# PowerShell:  irm https://astral.sh/uv/install.ps1 | iex

# 2. Get the source.
git clone https://github.com/AarontheGalaxy/fetchlark.git
cd fetchlark

# 3. Install the Python interpreter the project targets.
uv python install 3.12

# 4. Create the environment and install every dependency, including dev tools.
uv sync
```

Verify:

```bash
uv run fetchlark --version        # expected: fetchlark 0.1.0
uv run pytest -q                  # expected: all tests pass, no failures
```

### (b) With pip and a virtual environment

```bash
git clone https://github.com/AarontheGalaxy/fetchlark.git
cd fetchlark

python3.12 -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate

python -m pip install --upgrade pip
python -m pip install .
```

Verify:

```bash
fetchlark --version               # expected: fetchlark 0.1.0
python -c "import fetchlark; print(fetchlark.__version__)"   # expected: 0.1.0
```

### (c) Editable install, for development

```bash
git clone https://github.com/AarontheGalaxy/fetchlark.git
cd fetchlark

python3.12 -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate

python -m pip install --upgrade pip
python -m pip install -e ".[dev]" || python -m pip install -e . \
    ruff mypy pytest pytest-qt pytest-cov pre-commit

pre-commit install
```

Verify:

```bash
python -m fetchlark --version     # expected: fetchlark 0.1.0
pytest -q                         # expected: all tests pass, no failures
mypy                              # expected: Success: no issues found
```

Editable installs point at your working tree, so source edits take effect
without reinstalling.

---

## Quick start

Graphical:

```bash
uv sync && uv run python -m fetchlark
```

Then paste an address, press **Fetch details**, choose a format, press **Add to
queue**.

Command line:

```bash
uv run fetchlark --list-formats "https://example.com/watch?v=PLACEHOLDER"
uv run fetchlark -d ~/Media "https://example.com/watch?v=PLACEHOLDER"
```

---

## Usage guide, graphical interface

For what happens underneath each step — the workers, the signals, the yt-dlp
calls — see
[docs/architecture.md](docs/architecture.md#what-the-interface-does-behind-each-action).

1. **Add an item.** Paste an address and press **Fetch details** (or Return).
   The status bar reads `Reading details for …`, then a summary appears as
   `Title — Publisher — 2:05` with the format list populated. Only metadata is
   fetched; no media is transferred. A failure produces a one-sentence dialog,
   with the technical detail in the log file.
2. **Choose a format.** Entries read `1080p (312.0 MiB)`, `720p (148.0 MiB)`,
   `Audio only (4.1 MiB)`, ordered best first with the best video preselected.
   Choosing a video-only stream is safe: it is paired with the best audio track
   and merged by FFmpeg automatically.
3. **Queue it.** Press **Add to queue**. A row appears with the title, format,
   state `Queued` and an empty bar. Past the concurrency limit, it waits.
4. **Watch progress.** The state moves to `Downloading` while the Rate,
   Remaining and Size columns update — `1.2 MiB/s`, `0:47`. At the end the
   state becomes `Processing` while FFmpeg works, then `Completed`.
5. **Cancel, pause, resume.** Select a row and press the matching button.
   Cancelling and pausing take effect at the next progress sample, typically
   within a fraction of a second. **Resume** picks up close to where it stopped,
   because the partial file is appended to rather than discarded.
6. **Change destination and file name.** **Settings…** offers a folder picker,
   the file name template, the concurrency limit and log verbosity. A template
   yt-dlp cannot expand is refused with an explanation. The concurrency limit
   applies at once; destination and template apply to tasks queued afterwards.
   See [docs/configuration.md](docs/configuration.md) for every setting, the
   precedence order and the full template syntax.
7. **When something fails.** A dialog shows one sentence — for example `There is
   not enough free space on the destination drive.` The row moves to `Failed`
   and hovering shows the same message; the traceback goes to the log file.
   [docs/troubleshooting.md](docs/troubleshooting.md) lists the common causes.

---

## Usage guide, command line

Fetchlark is also a complete headless tool, driven by the same core as the
window. It can list formats, print metadata as JSON, download several addresses
at once, and choose formats by identifier, height or audio-only.

```bash
fetchlark --list-formats "https://example.com/watch?v=PLACEHOLDER"
fetchlark --max-height 720 --dest ~/Media "https://example.com/watch?v=PLACEHOLDER"
```

Every flag, the exit codes, and seven worked examples are in
**[docs/cli.md](docs/cli.md)**.

---

## Configuration

Settings live in a small JSON document in the platform configuration directory —
`~/.config/fetchlark/settings.json` on Linux, and the equivalent on macOS and
Windows. Four sources are consulted in order: command-line flags, then
`FETCHLARK_*` environment variables, then that file, then the built-in defaults.
File names come from a yt-dlp output template, `%(title)s [%(id)s].%(ext)s` by
default.

The complete settings table, an annotated example file, and the template field
reference are in **[docs/configuration.md](docs/configuration.md)**.

---

## Architecture

The application is strictly layered. `core/`, `config/` and `storage/` are
headless and may never import PySide6 — a rule enforced both by a ruff
banned-import rule and by a run-time test — so the majority of the code is
testable with no display server. `gui/` and `cli.py` are two thin presentation
layers over that same core, each supplying its own concurrency and its own
progress rendering.

The layer diagram, a paragraph on every module, a step-by-step trace from
address to finished file naming the actual functions, the threading model, and
the annotated directory tree are in
**[docs/architecture.md](docs/architecture.md)**.

---

## Development

```bash
uv sync && uv run pre-commit install
uv run pytest && uv run mypy && uv run ruff check .
```

The test suite performs no network access whatsoever: yt-dlp is always mocked
and socket creation is blocked by an autouse fixture. Continuous integration
runs ruff, mypy and pytest on Ubuntu and Windows against Python 3.12 and 3.13.

Environment setup, the full command list, the mocking strategy, how to write a
test for a new core function, and how to reproduce a CI failure locally are in
**[docs/development.md](docs/development.md)**.

---

## Troubleshooting

Most problems have one of a handful of causes: FFmpeg missing from `PATH`, the
Qt platform plugin failing to load on Linux, an unwritable destination, or an
out-of-date yt-dlp after a site changes.

Ten entries in symptom / cause / fix form, plus the FAQ, are in
**[docs/troubleshooting.md](docs/troubleshooting.md)**.

---

## Roadmap

- [ ] Playlist support with per-item selection
- [ ] Subtitle download with language selection
- [ ] History tab backed by SQLite
- [ ] Light and dark theme

---

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) covers this in depth. In brief: branch from
`main` as `<type>/<short-description>` (`feat/playlist-selection`,
`fix/eta-rounding`); write Conventional Commits (`feat:`, `fix:`, `refactor:`,
`test:`, `docs:`, `chore:`), one per logical feature, with the application
running at every commit; and make every check pass before opening a pull
request:

```bash
make check      # lint, type check, tests with coverage, dependency audit
```

`make check` runs exactly what CI runs, in the same order. Windows users run
the same command; `make.bat` takes the same targets. See
[docs/development.md](docs/development.md) for the full target list.

Reviewers look at correctness including the error paths, respect for the
layering rule, tests for new behaviour, clean strict-mode typing, and clarity.

---

## Legal and responsible use

Fetchlark is a general-purpose front end for the yt-dlp library. It performs no
site-specific processing of its own.

You are solely responsible for complying with the terms of service of any site
you access and with the copyright law of your jurisdiction. Whether a
particular download is lawful depends on the content, the site, and where you
are; this document is not legal advice.

The project is intended for content you own, content you have permission to
download, and content that is in the public domain or published under an open
licence.

The project does not circumvent access controls. It contains no handling of DRM
or Widevine, no bypass of age restrictions, membership gates, paywalls or
geographic restrictions, no reading or importing of browser cookies, no
simulation of a logged-in session, and no rate-limit evasion, address rotation
or automated challenge solving. Pull requests adding such capabilities will be
rejected, and issues requesting them will be closed.

---

## License

Fetchlark is released under the MIT License. See [LICENSE](LICENSE) for the
full text.

### Third-party licenses

| Project | License | Note |
|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | The Unlicense | Public-domain dedication; imported as a library |
| [FFmpeg](https://ffmpeg.org/) | LGPL v2.1+ or GPL v2+, depending on the build | Not bundled; expected on `PATH` |
| [PySide6](https://doc.qt.io/qtforpython/) | LGPL v3 | Dynamically linked at run time |
| [platformdirs](https://github.com/tox-dev/platformdirs) | MIT | |

Redistributing a built binary carries additional obligations under the LGPL —
in particular the recipient's ability to relink against a modified version of
the library, and the accompanying notices. **This project ships source only.**
There is no release workflow, no packaged executable and no build artefact in
the repository; the only binary files tracked are the placeholder screenshots
under `docs/screenshots/`. If you package Fetchlark for distribution, meeting
those obligations is your responsibility.

---

## Acknowledgements

The heavy lifting is done by two projects:

- **[yt-dlp](https://github.com/yt-dlp/yt-dlp)** and its contributors, who
  maintain extractors for over a thousand sites and keep them working as those
  sites change. Every capability this application appears to have is theirs.
- **[FFmpeg](https://ffmpeg.org/)**, which performs all merging, extraction and
  metadata embedding.

Thanks also to the Qt and PySide6 maintainers, and to the authors of ruff, mypy,
pytest and uv, which make the quality bar in this repository cheap to enforce.
