# Troubleshooting and FAQ

[← Back to the README](../README.md)

Each entry below names a symptom, its cause, and the fix. If none of them match,
open an issue with the log file attached; the paths are listed in the bug report
template.

## Troubleshooting

**1. `FFmpeg was not found on PATH`**
*Symptom:* a dialog on start-up, or exit code `3` on the command line.
*Cause:* FFmpeg is not installed, or its directory is not on `PATH`. On Windows
this usually means `PATH` was edited after the terminal was opened.
*Fix:* install it as shown in [Requirements](../README.md#requirements), open a new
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
[Configuration reference](./configuration.md#configuration-reference) and unset the override:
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
[Configuration reference](./configuration.md#configuration-reference) and the bug report template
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
scope; see [Legal and responsible use](../README.md#legal-and-responsible-use).

---
