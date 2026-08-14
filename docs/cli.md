# Command-line interface

[← Back to the README](../README.md)

Fetchlark ships a complete headless interface. It uses the same core as the
window, so the behaviour described here matches what the graphical interface
does — with one deliberate exception, noted under
[Pause and resume](#pause-and-resume).

## Usage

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

## Pause and resume

Pause and resume are **graphical-interface features only**, and deliberately so.
They depend on a long-lived queue object that keeps a task's cancellation event
and format specification alive between attempts, which a command that exits when
its work is done has nowhere to keep.

On the command line the equivalent is to interrupt with `Ctrl+C` and run the
same command again: `continuedl` is always enabled, so yt-dlp appends to the
existing `.part` file rather than starting over.
