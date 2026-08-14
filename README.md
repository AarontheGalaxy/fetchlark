# Fetchlark

A graphical and command-line front end for the yt-dlp media library.

[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![CI](https://github.com/example/fetchlark/actions/workflows/ci.yml/badge.svg)](https://github.com/example/fetchlark/actions/workflows/ci.yml)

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
[Architecture](#architecture).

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

The files committed under `docs/screenshots/` are placeholders. To regenerate
them with real captures:

```bash
uv run python -m fetchlark                # start the application
# capture the window with your platform's screenshot tool:
#   Linux:   gnome-screenshot -w -f docs/screenshots/main-window.png
#   macOS:   screencapture -iW docs/screenshots/main-window.png
#   Windows: use Snip & Sketch (Win+Shift+S) and save to the same path
```

Keep the four file names above unchanged so that the table keeps working, and
use a placeholder or openly licensed item in any capture — do not screenshot a
commercial media page.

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
| Command-line mode with the same capabilities | Done | See [Usage guide, command line](#usage-guide-command-line) |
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
not on `PATH`; see [Troubleshooting](#troubleshooting).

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
git clone https://github.com/example/fetchlark.git
cd fetchlark

# 3. Install the Python interpreter the project targets.
uv python install 3.12

# 4. Create the environment and install every dependency, including dev tools.
uv sync
```

Verify:

```bash
uv run fetchlark --version        # expected: fetchlark 0.1.0
uv run pytest -q                  # expected: 140 passed
```

### (b) With pip and a virtual environment

```bash
git clone https://github.com/example/fetchlark.git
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
git clone https://github.com/example/fetchlark.git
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
pytest -q                         # expected: 140 passed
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

### 1. Add an item

**You do:** paste an address into the field at the top and press **Fetch
details** (or Return).

**You see:** the field and button grey out, the status bar reads
`Reading details for …`, and a moment later a summary line appears in the form
`Title — Publisher — 2:05`, with the format list populated.

**Behind the scenes:** `MainWindow.fetch_details` creates an `ExtractionWorker`
and hands it to the global `QThreadPool`. On that thread,
`fetchlark.core.extractor.fetch_media_info` calls `YoutubeDL.extract_info(url,
download=False)` — no bytes of media are transferred. The resulting dictionary
is converted into an immutable `MediaInfo` and emitted back to the main thread
through a Qt signal.

If the address is not supported, or the request fails, a dialog appears with a
one-sentence explanation; the underlying exception and traceback are appended to
the log file.

### 2. Choose a format

**You do:** open the **Format** list and pick an entry.

**You see:** entries such as `1080p (312.0 MiB)`, `720p (148.0 MiB)` and
`Audio only (4.1 MiB)`, ordered best first. The best video option is
preselected.

**Behind the scenes:** `extractor.enumerate_formats` drops streams that carry
neither video nor audio (storyboards, for example), sorts the video streams by
height and frame rate, and appends one synthetic **Audio only** entry
representing the best audio stream. When you queue the task,
`extractor.build_format_spec` turns your choice into a yt-dlp format
specification: a video-only stream becomes `137+bestaudio/137` so that FFmpeg
merges it with sound, while the audio-only entry becomes `bestaudio/best`.

### 3. Queue the download

**You do:** press **Add to queue**.

**You see:** a new row in the table with the title, chosen format, state
`Queued`, and an empty progress bar. The status bar confirms the addition.

**Behind the scenes:** a `DownloadTask` is created from the current settings
(destination and file name template) and passed to `DownloadQueue.submit`,
which allocates a `threading.Event` for cancellation and starts a
`DownloadWorker` on the queue's own thread pool. If the number of running
downloads has reached the concurrency limit, the pool holds the task until a
slot frees up.

### 4. Watch progress

**You see:** the state changes to `Downloading`, the bar fills, and the Rate,
Remaining and Size columns update continuously — for example `1.2 MiB/s` and
`0:47`. When the transfer ends, the state becomes `Processing` while FFmpeg
merges or extracts, then `Completed`.

**Behind the scenes:** yt-dlp calls the progress hook installed by
`core.downloader.run_download` on the worker thread. The hook converts each
dictionary into an immutable `ProgressUpdate` and emits it as a Qt signal; Qt
queues the signal onto the main thread, where `MainWindow.on_progress` redraws
that single row. No worker thread ever touches a widget.

### 5. Cancel, pause, resume

**You do:** select a row, then press **Cancel**, **Pause** or **Resume**.

**You see:** `Cancel` moves the row to `Cancelled`, `Pause` moves it to
`Paused`, and `Resume` restarts a paused or cancelled row, with the bar picking
up close to where it stopped rather than at zero.

**Behind the scenes:** yt-dlp offers no cancellation call, so the queue sets the
task's `threading.Event`. At the next progress sample the hook notices, raises
an internal exception, and the download unwinds, leaving the `.part` file on
disk. `Resume` submits the task again with the same format specification;
because `continuedl` is enabled, yt-dlp appends to the existing partial file.
Pause and cancel differ only in bookkeeping: the queue remembers which of the
two you asked for and labels the final state accordingly.

### 6. Change the destination folder and file name template

**You do:** press **Settings…**, then **Choose folder…** to pick a directory,
edit the template if you want, set the concurrency limit, and press **OK**.

**You see:** the dialog closes and the status bar reads `Settings saved.` A bad
template is refused with an explanation and the dialog stays open.

**Behind the scenes:** the template is checked with
`YoutubeDL.validate_outtmpl` before the dialog will close, so an unusable
template can never reach the queue. On acceptance the settings are written to
the JSON file described in [Configuration reference](#configuration-reference),
and the new concurrency limit is applied to the thread pool immediately.
Downloads already running are not disturbed; the destination and template apply
to tasks queued from that point on.

### 7. When something fails

**You see:** a dialog with a single sentence — for example
`There is not enough free space on the destination drive.` The row moves to
`Failed`, and hovering over it shows the same message.

**Behind the scenes:** yt-dlp's exception is caught at the boundary of `core/`,
logged in full with its traceback, and re-raised as a domain exception
(`DiskFull`, `NetworkError`, `UnsupportedURL`, `DownloadFailed`,
`FFmpegMissing`) carrying a short message from `strings.py`. The interface only
ever shows that short message; everything else is in the log file.

---

## Usage guide, command line

```
fetchlark [-h] [--version] [-f FORMAT_ID] [-a] [--max-height PIXELS]
          [-d PATH] [-t TEMPLATE] [-c N] [-F] [--json] [-q] [-v]
          [URL ...]
```

### Flags

| Flag | Type | Default | Description |
|---|---|---|---|
| `URL ...` | string, repeatable | none | Addresses to download. With none given, the help text is printed and the exit code is `0`. |
| `-h`, `--help` | flag | — | Print the help text and exit. |
| `--version` | flag | — | Print `fetchlark 0.1.0` and exit. |
| `-f`, `--format` | string | unset | Exact format identifier, as shown by `--list-formats`. Overrides `--max-height` and `--audio-only`. |
| `-a`, `--audio-only` | flag | `false` | Download the audio-only stream instead of a video stream. |
| `--max-height` | integer | unset | Highest acceptable vertical resolution in pixels. The best option at or below it is chosen; if none qualifies, the smallest available is used. |
| `-d`, `--dest` | path | `~/Downloads/fetchlark` | Directory for finished files. Created if it does not exist. |
| `-t`, `--template` | string | `%(title)s [%(id)s].%(ext)s` | yt-dlp output template. Validated before anything is downloaded. |
| `-c`, `--concurrency` | integer | `2` | Addresses downloaded at the same time. Clamped to 1–8. |
| `-F`, `--list-formats` | flag | `false` | List available formats and exit without downloading. Does not require FFmpeg. |
| `--json` | flag | `false` | Print metadata as JSON and exit without downloading. Does not require FFmpeg. |
| `-q`, `--quiet` | flag | `false` | Suppress progress and summary output. Errors are still written to standard error. |
| `-v`, `--verbose` | flag | `false` | Write debug-level detail to the log file. Does not change terminal output. |

Exit codes: `0` success, `1` at least one address failed or the template was
unusable, `2` a usage error from the argument parser, `3` FFmpeg is required but
was not found.

### Worked examples

**1. Inspect an item without downloading it.**

```bash
fetchlark --list-formats "https://example.com/watch?v=PLACEHOLDER"
```

Prints the summary line and one row per selectable format, including the
`audio-only` entry. Nothing is written to disk and FFmpeg is not required.

**2. Download the best available quality with the defaults.**

```bash
fetchlark "https://example.com/watch?v=PLACEHOLDER"
```

Chooses the highest-resolution video stream, pairs it with the best audio
track, merges the two with FFmpeg, and writes the result to
`~/Downloads/fetchlark`.

**3. Cap the resolution to save space.**

```bash
fetchlark --max-height 720 "https://example.com/watch?v=PLACEHOLDER"
```

Picks the best option at or below 720 pixels tall.

**4. Audio-only extraction into a chosen folder.**

```bash
fetchlark --audio-only --dest ~/Media/spoken "https://example.com/watch?v=PLACEHOLDER"
```

Downloads the audio stream alone and asks FFmpeg to write it as a standalone
audio file, into `~/Media/spoken`.

**5. Several addresses at once with a custom file name.**

```bash
fetchlark --concurrency 3 \
          --template "%(uploader)s/%(upload_date>%Y-%m-%d)s %(title)s.%(ext)s" \
          "https://example.com/watch?v=PLACEHOLDER" \
          "https://example.com/watch?v=PLACEHOLDER2" \
          "https://example.com/watch?v=PLACEHOLDER3"
```

Runs three downloads simultaneously and files each one under a per-publisher
directory with a dated name.

**6. Machine-readable metadata for a script.**

```bash
fetchlark --json "https://example.com/watch?v=PLACEHOLDER" | jq '.formats[].format_id'
```

Prints the metadata as JSON — title, publisher, duration, and every format —
for another tool to consume.

**7. An exact format identifier, quietly, with a verbose log.**

```bash
fetchlark --format 137 --quiet --verbose "https://example.com/watch?v=PLACEHOLDER"
echo $?     # 0 on success, 1 on failure
```

Useful in scripts and scheduled jobs: nothing is written to the terminal, but
the log file records every step.

---

## Configuration reference

### File location

| Platform | Path |
|---|---|
| Linux | `~/.config/fetchlark/settings.json` |
| macOS | `~/Library/Application Support/fetchlark/settings.json` |
| Windows | `%LOCALAPPDATA%\fetchlark\settings.json` |

The file is created when you press **OK** in the settings dialog. It is not
created automatically at start-up; if it is missing, the built-in defaults are
used.

### Settings

| Key | Type | Default | Description | Valid values |
|---|---|---|---|---|
| `destination` | string (path) | `~/Downloads/fetchlark` | Directory finished files are written to. `~` is expanded. | Any writable directory path |
| `output_template` | string | `%(title)s [%(id)s].%(ext)s` | yt-dlp output template for file names. | Any template accepted by `YoutubeDL.validate_outtmpl` |
| `concurrency` | integer | `2` | Downloads allowed to run at the same time. | `1`–`8`; values outside the range are clamped |
| `verbose_logging` | boolean | `false` | Whether the log file records debug-level detail. | `true`, `false` |

Unknown keys are ignored and a value of the wrong type is replaced by the
default, in both cases with a warning in the log file. A malformed or
unreadable file never prevents start-up.

### Example configuration file

```jsonc
{
  // Where finished files are written. Created if it does not exist.
  "destination": "/home/example/Media/fetchlark",

  // File name template. See the filename template reference below.
  "output_template": "%(uploader)s/%(title)s [%(id)s].%(ext)s",

  // Simultaneous downloads, 1 to 8. Higher is not always faster.
  "concurrency": 3,

  // Debug-level detail in the log file. Useful when reporting a problem.
  "verbose_logging": false
}
```

JSON does not permit comments; strip them before use. A valid copy of the same
file:

```json
{
  "destination": "/home/example/Media/fetchlark",
  "output_template": "%(uploader)s/%(title)s [%(id)s].%(ext)s",
  "concurrency": 3,
  "verbose_logging": false
}
```

### Precedence

From highest to lowest:

1. **Command-line flags** — `--dest`, `--template`, `--concurrency`,
   `--verbose`. A flag you do not pass has no effect on lower levels.
2. **Environment variables** — `FETCHLARK_DESTINATION`,
   `FETCHLARK_OUTPUT_TEMPLATE`, `FETCHLARK_CONCURRENCY`. An empty or
   non-numeric value is ignored with a warning.
3. **Configuration file** — the JSON document described above.
4. **Built-in defaults** — the Default column in the table.

For example, with `concurrency: 2` in the file and
`FETCHLARK_CONCURRENCY=5` in the environment, `fetchlark -c 1 URL` runs one
download at a time; without `-c`, it runs five.

---

## Filename template reference

The template is passed to yt-dlp unchanged, so the full
[output template syntax](https://github.com/yt-dlp/yt-dlp#output-template) is
available. The essentials:

- A field is written `%(name)s`, where `s` is the printf-style conversion.
  Numeric fields accept `d`, for example `%(view_count)d`.
- Field names may be padded and truncated: `%(title).100s` keeps the first 100
  characters.
- A date field may be reformatted with `>`: `%(upload_date>%Y-%m-%d)s`.
- A `/` in the template creates a subdirectory beneath the destination.
- Always end with `.%(ext)s` so that the container extension is correct.
- Characters illegal on the current file system are replaced by yt-dlp.

Commonly available fields:

| Field | Meaning |
|---|---|
| `%(title)s` | Item title |
| `%(id)s` | Extractor-assigned identifier |
| `%(ext)s` | Container extension chosen after post-processing |
| `%(uploader)s` | Publisher name |
| `%(uploader_id)s` | Publisher identifier |
| `%(upload_date)s` | Publication date as `YYYYMMDD` |
| `%(duration)d` | Duration in seconds |
| `%(resolution)s` | For example `1920x1080` |
| `%(height)d`, `%(width)d` | Frame dimensions |
| `%(fps)d` | Frames per second |
| `%(format_id)s` | Identifier of the downloaded format |
| `%(filesize)d` | Size in bytes, when reported |
| `%(view_count)d`, `%(like_count)d` | Engagement counts, when reported |
| `%(extractor)s` | Name of the extractor that handled the address |
| `%(playlist)s`, `%(playlist_index)d` | Playlist name and position, when applicable |
| `%(autonumber)d` | Sequential counter across one invocation |

Availability depends on the site; a field the extractor does not provide is
rendered as `NA`.

### Example templates

| Template | Resulting file name |
|---|---|
| `%(title)s [%(id)s].%(ext)s` | `Openly Licensed Sample [PLACEHOLDER].mp4` |
| `%(id)s.%(ext)s` | `PLACEHOLDER.mp4` |
| `%(uploader)s/%(title)s.%(ext)s` | `Example Publisher/Openly Licensed Sample.mp4` |
| `%(upload_date>%Y-%m-%d)s %(title).60s.%(ext)s` | `2026-03-14 Openly Licensed Sample.mp4` |
| `%(extractor)s/%(autonumber)03d %(title)s [%(height)dp].%(ext)s` | `Generic/001 Openly Licensed Sample [1080p].mp4` |

---

## Architecture

### Layers

```mermaid
flowchart TD
    subgraph presentation["Presentation (may import PySide6)"]
        GUI["gui/main_window.py<br/>gui/widgets/*"]
        WORKERS["gui/workers.py<br/>QRunnable + QThreadPool"]
        CLI["cli.py<br/>argparse + ThreadPoolExecutor"]
    end

    subgraph headless["Headless (must NOT import PySide6)"]
        CORE["core/extractor.py<br/>core/downloader.py<br/>core/postprocess.py"]
        MODELS["core/models.py<br/>core/errors.py<br/>core/constants.py"]
        CONFIG["config/settings.py"]
        STORAGE["storage/ (planned)"]
    end

    subgraph external["External"]
        YTDLP["yt-dlp (library)"]
        FFMPEG["FFmpeg (on PATH)"]
    end

    GUI --> WORKERS
    GUI --> CONFIG
    WORKERS --> CORE
    CLI --> CORE
    CLI --> CONFIG
    CORE --> MODELS
    CONFIG --> MODELS
    CORE --> YTDLP
    YTDLP --> FFMPEG
```

The single rule that shapes everything: **nothing under `core/`, `config/` or
`storage/` may import PySide6.** It is enforced twice — statically by a ruff
banned-import rule (`TID251`) and at run time by `tests/test_layering.py`,
which imports each headless module in a subprocess with `PySide6` poisoned.
The payoff is that the majority of the code is testable with no display server
and no Qt event loop.

### Modules and their single responsibilities

- **`core/models.py`** — the vocabulary. `MediaInfo`, `FormatOption`,
  `ProgressUpdate` (all frozen), the mutable `DownloadTask`, the
  `DownloadState` enum, and the two formatting helpers `format_size` and
  `format_duration`. No behaviour beyond describing and rendering data.
- **`core/errors.py`** — the domain exceptions: `UnsupportedURL`,
  `ExtractionFailed`, `DownloadFailed`, `NetworkError`, `DiskFull`,
  `FFmpegMissing`, all deriving from `FetchlarkError` and each carrying a
  default display message.
- **`core/constants.py`** — every tuning value: timeouts, retry counts,
  concurrency bounds, the default template, exit codes. No magic numbers
  elsewhere.
- **`core/extractor.py`** — reading an address. `fetch_media_info` performs one
  metadata-only yt-dlp call; `enumerate_formats` turns the raw format list into
  `FormatOption` values; `select_format` applies the user's criteria;
  `build_format_spec` renders the choice back into yt-dlp's syntax.
- **`core/downloader.py`** — running one download. `run_download` owns the
  progress hooks, the cancellation check and the translation of yt-dlp
  exceptions into domain exceptions. It knows nothing about queues.
- **`core/postprocess.py`** — FFmpeg. `find_ffmpeg` and `require_ffmpeg` locate
  the binary; `postprocessor_options` decides between merging into one
  container and extracting audio alone, and whether to embed metadata and a
  thumbnail.
- **`config/settings.py`** — the settings document: locating it, loading it
  defensively, validating each field, saving it, and resolving the precedence
  order between flags, environment, file and defaults.
- **`gui/workers.py`** — the thread boundary. `ExtractionWorker` and
  `DownloadWorker` are `QRunnable`s; `DownloadQueue` owns the pool, the tasks,
  their cancellation events and the pause bookkeeping.
- **`gui/main_window.py`** — composition and nothing else. It wires widgets to
  the queue and redraws rows when signals arrive.
- **`gui/widgets/`** — one widget per file: `url_bar.py`,
  `format_selector.py`, `queue_table.py`, `settings_dialog.py`.
- **`cli.py`** — the headless interface: argument parsing, its own thread pool,
  progress rendering, exit codes.
- **`strings.py`** — every user-facing string in the application.
- **`logging_setup.py`** — the rotating file handler and the hook that captures
  otherwise-unhandled exceptions.

### What happens from address to file

1. `UrlBar._emit_submitted` emits `submitted` with the trimmed text.
2. `MainWindow.fetch_details` starts an `ExtractionWorker` on the global
   `QThreadPool`.
3. On the worker thread, `extractor.fetch_media_info` builds the options from
   `extractor.extraction_options` and calls
   `YoutubeDL.extract_info(url, download=False)`.
4. `extractor.media_info_from_payload` and `extractor.enumerate_formats`
   convert the raw dictionary into a frozen `MediaInfo`.
5. The worker emits `finished`; Qt marshals it to the main thread, where
   `MainWindow.on_details_ready` fills `FormatSelector`.
6. You press **Add to queue**. `MainWindow.add_selected_to_queue` reads
   `FormatSelector.selected_format`, builds a `DownloadTask` from the current
   settings, adds a row via `QueueTable.add_task`, and calls
   `DownloadQueue.submit` with `extractor.build_format_spec(option)`.
7. `DownloadQueue.submit` allocates a `threading.Event`, creates a
   `DownloadWorker` and starts it on the queue's pool. If every slot is busy,
   the pool holds it.
8. On the pool thread, `downloader.run_download` creates the destination
   directory, assembles the options with `downloader.download_options` (which
   merges in `postprocess.postprocessor_options`), and calls
   `YoutubeDL.extract_info(url, download=True)`.
9. yt-dlp calls the progress hook repeatedly.
   `downloader.progress_from_hook` converts each dictionary into a
   `ProgressUpdate`, `DownloadTask.apply` records it, and the worker emits it.
10. `MainWindow.on_progress` redraws that row via `QueueTable.update_task`.
11. When the transfer finishes, yt-dlp runs the post-processors: FFmpeg merges
    the video and audio streams, or extracts the audio, and embeds metadata.
    The post-processor hook reports the `Processing` state.
12. `run_download` marks the task `COMPLETED`, reads the final path out of the
    payload with `_resolve_output_path`, and returns. The worker emits
    `finished`; `DownloadQueue._on_worker_finished` settles the final state and
    re-emits it, and the row shows `Completed`.

On failure, step 8 or 9 raises; `run_download` logs the traceback, marks the
task `FAILED`, and raises a domain exception. `DownloadWorker.run` catches it
and emits `failed` with the short message.

### Threading model

**Qt main thread.** Every widget, the whole of `main_window.py`, and each slot
listed above. It never performs a network request, a file write or an FFmpeg
call, so the window cannot freeze on a slow server.

**Thread pools.** Two, deliberately. Extraction uses
`QThreadPool.globalInstance()`, so reading an address never waits behind
downloads. Downloads use the private pool owned by `DownloadQueue`, whose
`maxThreadCount` *is* the concurrency limit — the pool queues everything past
it. On the command line, the same core runs inside a
`concurrent.futures.ThreadPoolExecutor` sized the same way.

**Marshalling.** Workers own a `QObject` holding their signals. Because the
receiver lives on the main thread, Qt uses a queued connection: the argument is
placed on the main thread's event queue and delivered between events. Every
value crossing that boundary is a frozen dataclass (`MediaInfo`,
`ProgressUpdate`) or a `str`, so there is no shared mutable state to protect.
The one exception is `DownloadTask`, which the worker thread mutates in place;
it is only ever mutated by the single worker that owns it, and the main thread
only reads it while redrawing.

**Cancellation.** One `threading.Event` per task, created by
`DownloadQueue.submit` and held by both the queue and the worker. `cancel` and
`pause` set it on the main thread. The download thread checks it at the top of
every progress hook and raises an internal `_Cancelled` exception, which
unwinds yt-dlp and is caught in `run_download`. There is no polling, no
`Thread.kill`, and no shared lock — the event is the entire mechanism.
Cancellation is therefore cooperative: it takes effect at the next progress
sample, typically within a fraction of a second.

---

## Project layout

```
fetchlark/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   ├── bug_report.md          # Bug template: repro steps, log excerpt, environment
│   │   └── feature_request.md     # Feature template, including the out-of-scope checklist
│   └── workflows/
│       └── ci.yml                 # ruff, mypy and pytest on Ubuntu and Windows, 3.12 and 3.13
├── .gitignore                     # Python, virtualenv, Qt artefacts, downloads/, *.log, SQLite files
├── .pre-commit-config.yaml        # Whitespace hooks, ruff, ruff-format, mypy
├── CLAUDE.md                      # Architecture decisions, layering rules, command reference
├── CONTRIBUTING.md                # Branch naming, commits, required checks, review expectations
├── LICENSE                        # MIT
├── README.md                      # This document
├── docs/
│   └── screenshots/               # Placeholder captures referenced by the Screenshots section
│       ├── format-selection.png
│       ├── main-window.png
│       ├── queue-progress.png
│       └── settings-dialog.png
├── pyproject.toml                 # Metadata, dependencies, ruff, mypy, pytest and coverage config
├── uv.lock                        # Resolved dependency versions
├── src/
│   └── fetchlark/
│       ├── __init__.py            # Package version
│       ├── __main__.py            # `python -m fetchlark`: no arguments -> GUI, arguments -> CLI
│       ├── cli.py                 # Command-line interface: parsing, thread pool, progress, exit codes
│       ├── logging_setup.py       # Rotating file handler and the unhandled-exception hook
│       ├── strings.py             # Every user-facing string, ready for translation
│       ├── config/
│       │   ├── __init__.py        # Package docstring
│       │   └── settings.py        # JSON settings: load, validate, save, resolve precedence
│       ├── core/
│       │   ├── __init__.py        # Package docstring stating the no-toolkit rule
│       │   ├── constants.py       # Timeouts, retries, concurrency bounds, defaults, exit codes
│       │   ├── downloader.py      # run_download: progress hooks, cancellation, error translation
│       │   ├── errors.py          # Domain exceptions with display messages
│       │   ├── extractor.py       # Metadata extraction, format enumeration and selection
│       │   ├── models.py          # MediaInfo, FormatOption, DownloadTask, ProgressUpdate, DownloadState
│       │   └── postprocess.py     # FFmpeg detection and post-processor options
│       ├── gui/
│       │   ├── __init__.py        # The only package allowed to import Qt
│       │   ├── main_window.py     # Window composition and the graphical entry point
│       │   ├── workers.py         # QRunnable workers and DownloadQueue
│       │   └── widgets/
│       │       ├── __init__.py    # Package docstring
│       │       ├── format_selector.py  # Item summary and the format list
│       │       ├── queue_table.py      # One row per task, with a progress bar
│       │       ├── settings_dialog.py  # Destination, template, concurrency, verbosity
│       │       └── url_bar.py          # Address field and fetch button
│       └── storage/
│           └── __init__.py        # Reserved for the planned SQLite history
└── tests/
    ├── conftest.py                # Socket blocker, yt-dlp doubles, sample payload, temporary log directory
    ├── test_cli.py                # Command-line flags, exit codes, output rendering
    ├── test_downloader.py         # Options, progress mapping, cancellation, error translation
    ├── test_error_handling.py     # Display messages out, technical detail into the log file
    ├── test_extractor.py          # Payload mapping and exception translation
    ├── test_format_selection.py   # Selection criteria and format specifications
    ├── test_gui_queue.py          # Widgets, signals, concurrency, pause and resume
    ├── test_layering.py           # Enforces that headless packages never import PySide6
    ├── test_models.py             # Data structures and their display helpers
    ├── test_postprocess.py        # FFmpeg detection and post-processor options
    ├── test_settings.py           # Loading, validation, saving, precedence
    └── test_settings_dialog.py    # Dialog behaviour and template validation
```

---

## Development setup

```bash
# 1. Clone.
git clone https://github.com/example/fetchlark.git
cd fetchlark

# 2. Install the target interpreter and create the environment.
uv python install 3.12
uv sync

# 3. Install the pre-commit hooks.
uv run pre-commit install
```

Day-to-day commands:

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

A passing run looks like this:

```
$ uv run ruff check .
All checks passed!

$ uv run ruff format --check .
37 files already formatted

$ uv run mypy
Success: no issues found in 35 source files

$ uv run pytest
........................................................................ [ 51%]
....................................................................     [100%]
140 passed in 0.47s
```

With coverage, the summary ends:

```
TOTAL                                 517     15    134      9    96%
```

Coverage is measured only on `core/`, `config/` and `storage/` — the layers
that are supposed to be testable headlessly. The floor enforced in CI is 80%.

On a headless machine, or over SSH, set `QT_QPA_PLATFORM=offscreen` before
running the tests.

---

## Testing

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

The matrix is four jobs: `ubuntu-latest` and `windows-latest`, each with Python
`3.12` and `3.13`. `fail-fast` is off, so one failing combination does not hide
the others.

Each job installs uv, installs the Qt system libraries on Linux (`libegl1`,
`libxkbcommon-x11-0`, the `libxcb-*` set), runs `uv sync`, then:

1. `uv run ruff check .`
2. `uv run ruff format --check .`
3. `uv run mypy`
4. `uv run pytest --cov --cov-report=term-missing --cov-fail-under=80`

`QT_QPA_PLATFORM=offscreen` is set for the whole job so that widget tests run
without a display.

To reproduce a failure locally, run the same four commands in the same order:

```bash
QT_QPA_PLATFORM=offscreen uv run ruff check . \
  && uv run ruff format --check . \
  && uv run mypy \
  && uv run pytest --cov --cov-report=term-missing --cov-fail-under=80
```

To reproduce a failure specific to one interpreter, add `--python`:

```bash
uv sync --python 3.13 && uv run --python 3.13 pytest
```

Failures that appear only on Windows are almost always path handling — a
hard-coded `/`, or a `Path` compared against a string. Failures that appear only
on Linux CI are almost always a missing Qt system library or a forgotten
`QT_QPA_PLATFORM=offscreen`.

---

## Troubleshooting

**1. `FFmpeg was not found on PATH`**
*Symptom:* a dialog on start-up, or exit code `3` on the command line.
*Cause:* FFmpeg is not installed, or its directory is not on `PATH`. On Windows
this usually means `PATH` was edited after the terminal was opened.
*Fix:* install it as shown in [Requirements](#requirements), open a new
terminal, and confirm with `ffmpeg -version`. `--list-formats` and `--json`
work without it.

**2. `qt.qpa.plugin: Could not load the Qt platform plugin "xcb"` on Linux**
*Symptom:* the application aborts immediately with that message.
*Cause:* the X11 client libraries the Qt plugin loads at run time are missing.
*Fix:*

```bash
sudo apt install -y libegl1 libgl1 libxkbcommon-x11-0 libdbus-1-3 \
  libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
  libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0
```

On a machine with no display at all, use the command line, or set
`QT_QPA_PLATFORM=offscreen`. To see which library is missing, run with
`QT_DEBUG_PLUGINS=1`.

**3. Permission denied on the destination folder**
*Symptom:* the task fails immediately; the log shows `PermissionError` or
`Errno 13`.
*Cause:* the destination is not writable by your account — a system directory,
another user's home, or a read-only mount.
*Fix:* choose a directory you own via **Settings…**, or pass `--dest`. Check
with `test -w /path/to/folder && echo writable`.

**4. Extraction fails on a site that used to work**
*Symptom:* `Could not read information for that address.` for one site while
others still work.
*Cause:* the site changed and the installed yt-dlp predates the fix. This is
the single most common failure, and it is not a Fetchlark bug.
*Fix:*

```bash
uv sync --upgrade-package yt-dlp
uv run python -c "import yt_dlp; print(yt_dlp.version.__version__)"
```

Fetchlark will never work around a site change by patching extractor logic;
that belongs upstream.

**5. Disk full during a download**
*Symptom:* `There is not enough free space on the destination drive.` partway
through.
*Cause:* the volume filled up. Remember that merging needs room for the video
stream, the audio stream and the merged output at the same time — budget about
twice the final size.
*Fix:* free space or change the destination, then select the row and press
**Resume**; the transfer continues from the partial file.

**6. Corrupted or leftover partial files**
*Symptom:* `.part` or `.ytdl` files accumulate; a resumed download produces an
unplayable file.
*Cause:* a resumed transfer whose remote file changed between attempts, or an
interruption during post-processing.
*Fix:* delete the partial files and start over:

```bash
find ~/Downloads/fetchlark -name '*.part' -o -name '*.ytdl' -delete
```

A completed file that will not play usually means post-processing did not run —
check the log for FFmpeg errors.

**7. High memory use on a large playlist**
*Symptom:* memory climbs steadily when an address expands to hundreds of items.
*Cause:* metadata for the whole list is held at once, and each simultaneous
download holds its own buffers.
*Fix:* lower the concurrency limit to `1` or `2`, and queue items in batches.
Per-item playlist selection is on the roadmap; until then, prefer individual
addresses for very large lists.

**8. The window freezes**
*Symptom:* the interface stops repainting; the system marks it unresponsive.
*Cause:* something is blocking the main thread. Every download and extraction
is supposed to be on a pool thread, so this indicates a real bug — most likely
a slot doing work it should have delegated.
*Fix:* it usually recovers once the operation ends. Please report it: attach
the log file, say what you were doing, and note whether a download was running.
A stack trace helps:

```bash
py-spy dump --pid $(pgrep -f "python -m fetchlark")
```

**9. `ModuleNotFoundError: No module named 'PySide6'`**
*Symptom:* the graphical interface fails to start; the command line works.
*Cause:* the environment was created without the graphical dependency, or the
wrong interpreter is active.
*Fix:* `uv sync`, then start with `uv run python -m fetchlark` so the project
environment is used.

**10. Settings changes appear to be ignored**
*Symptom:* the destination in the dialog is not where files are written.
*Cause:* a higher-precedence source is winning — a `FETCHLARK_DESTINATION`
environment variable, or a `--dest` flag.
*Fix:* check the precedence order in
[Configuration reference](#configuration-reference) and unset the override:
`env | grep FETCHLARK`.

---

## FAQ

**Which sites are supported?**
Whichever ones yt-dlp supports — over a thousand. Fetchlark contains no
site-specific logic at all. Run `yt-dlp --list-extractors` in the project
environment for the current list.

**Why does it need FFmpeg?**
High-resolution streams are usually distributed as separate video and audio
tracks. FFmpeg merges them into one file, produces the audio-only output, and
embeds metadata and thumbnails. Without it, only formats that already contain
both tracks would work, and those are typically low resolution.

**Where are my files, settings and logs?**
Files go to the destination — `~/Downloads/fetchlark` unless you change it.
Settings and log paths are listed in
[Configuration reference](#configuration-reference) and the bug report template
respectively.

**Can I run it without a graphical environment?**
Yes. `fetchlark` is a complete command-line interface with the same
capabilities; it never imports Qt unless you start the window.

**Does it work behind a proxy?**
yt-dlp honours the standard `HTTP_PROXY` and `HTTPS_PROXY` environment
variables, and they will be respected. Fetchlark exposes no proxy setting of
its own and will not add features for rotating addresses or evading rate
limits.

**How do I download only the audio?**
Choose the **Audio only** entry in the format list, or pass `--audio-only`.
This is ordinary audio-only extraction, performed by FFmpeg on a stream the
site itself publishes.

**Why is my download slower than another tool's?**
The default concurrency is two, and a single connection per download is used.
Raising concurrency helps when downloading several items; it will not speed up
one item. Fetchlark does not implement multi-connection downloading.

**Can I add a feature that logs into a site?**
No. Reading browser cookies and simulating a logged-in session are out of
scope; see [Legal and responsible use](#legal-and-responsible-use).

---

## Roadmap

- [ ] Playlist support with per-item selection
- [ ] Subtitle download with language selection
- [ ] History tab backed by SQLite
- [ ] Light and dark theme

---

## Contributing

`CONTRIBUTING.md` covers this in depth. In brief:

**Branch naming.** Branch from `main`, one logical change per branch, named
`<type>/<short-description>` — for example `feat/playlist-selection`,
`fix/eta-rounding`, `docs/troubleshooting-windows`.

**Commit convention.** Conventional Commits: `feat:`, `fix:`, `refactor:`,
`test:`, `docs:`, `chore:`. One commit per logical feature, and the application
must run at every commit.

**Required checks before opening a pull request.**

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov --cov-report=term-missing --cov-fail-under=80
```

All four must pass. CI runs the same commands on two operating systems and two
interpreters.

**Code review expectations.** Reviewers look at correctness including the error
paths, respect for the layering rule, test coverage of new behaviour, clean
strict-mode typing, and clarity. Authors: keep pull requests small, explain what
you changed and why, and state what you tested. Reviewers: be specific, and
separate blocking concerns from suggestions.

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
There is no release workflow, no packaged executable and no binary artefact in
the repository. If you package Fetchlark for distribution, meeting those
obligations is your responsibility.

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
