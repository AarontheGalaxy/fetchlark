# Architecture

[← Back to the README](../README.md)

How the application is put together, what each module is responsible for, what
happens between pressing a button and a file appearing, and which thread each
part of that runs on.

## Design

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
- **`core/postprocess.py`** — FFmpeg. `find_ffmpeg` locates the binary;
  `postprocessor_options` decides between merging into one
  container and extracting audio alone, and whether to embed metadata and a
  thumbnail.
- **`core/paths.py`** — output path safety. `sanitize_component` rewrites
  Windows device names, strips trailing dots, spaces and control characters,
  and bounds a component to 200 UTF-8 bytes without splitting a character;
  `ensure_within` refuses any resolved path that falls outside the resolved
  destination. Both sides are resolved through symlinks first.
  `PartialFileTracker` records the files a run is writing so that an
  interrupted run — `Ctrl+C` on the command line, or closing the window — can
  delete them.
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

## What the interface does behind each action

The [usage walkthrough](../README.md#usage-guide-graphical-interface) describes
what you click and what you see. This is what happens underneath, action by
action.

**Adding an address.** `MainWindow.fetch_details` creates an `ExtractionWorker`
and hands it to the global `QThreadPool`. On that thread,
`fetchlark.core.extractor.fetch_media_info` calls
`YoutubeDL.extract_info(url, download=False)` — no bytes of media are
transferred. The resulting dictionary becomes an immutable `MediaInfo`, emitted
back to the main thread as a Qt signal. A failure produces a one-sentence
dialog; the exception and its traceback go to the log file.

**Choosing a format.** `extractor.enumerate_formats` drops streams that carry
neither video nor audio (storyboards, for example), sorts the video streams by
height and frame rate, and appends one synthetic **Audio only** entry
representing the best audio stream. `extractor.build_format_spec` then turns the
choice into a yt-dlp format specification: a video-only stream becomes
`137+bestaudio/137` so that FFmpeg merges it with sound, while the audio-only
entry becomes `bestaudio/best`.

**Queueing.** A `DownloadTask` is built from the current settings and passed to
`DownloadQueue.submit`, which allocates a `threading.Event` for cancellation and
starts a `DownloadWorker` on the queue's own pool. Once the concurrency limit is
reached, the pool holds further tasks until a slot frees up.

**Watching progress.** yt-dlp calls the progress hook installed by
`core.downloader.run_download` on the worker thread. The hook converts each
dictionary into an immutable `ProgressUpdate` and emits it; Qt queues the signal
onto the main thread, where `MainWindow.on_progress` redraws that single row. No
worker thread ever touches a widget.

**Cancelling, pausing, resuming.** yt-dlp offers no cancellation call, so the
queue sets the task's `threading.Event`. At the next progress sample the hook
notices, raises an internal exception, and the download unwinds, leaving the
`.part` file on disk. **Resume** submits the task again with the same format
specification; because `continuedl` is enabled, yt-dlp appends to that partial
file. Pause and cancel differ only in bookkeeping — the queue remembers which
you asked for and labels the final state accordingly.

**Changing settings.** The template is checked with
`YoutubeDL.validate_outtmpl` before the dialog will close, so an unusable
template can never reach the queue. On acceptance the settings are written to
disk and the new concurrency limit is applied to the pool immediately. Downloads
already running are undisturbed; the destination and template apply to tasks
queued from that point on.

**Failing.** yt-dlp's exception is caught at the boundary of `core/`, logged in
full with its traceback, and re-raised as a domain exception (`DiskFull`,
`NetworkError`, `UnsupportedURL`, `DownloadFailed`, `FFmpegMissing`) carrying a
short message from `strings.py`. The interface only ever shows that short
message; everything else is in the log file.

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
│       │   ├── paths.py           # Component sanitising and destination containment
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
    ├── test_paths.py              # Property-based path safety: sanitising and containment
    ├── test_postprocess.py        # FFmpeg detection and post-processor options
    ├── test_settings.py           # Loading, validation, saving, precedence
    └── test_settings_dialog.py    # Dialog behaviour and template validation
```

---
