# Configuration and file name templates

[← Back to the README](../README.md)

Every setting has four possible sources, and every finished file gets its name
from a template that yt-dlp expands. Both are documented here.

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

### Path safety

Two rules apply to every finished file, in both interfaces.

**A template may create subfolders, but it can never write outside the
destination.** `%(uploader)s/%(title)s.%(ext)s` is a supported and ordinary
thing to want, so separators are not banned. Instead the resolved output path
is compared against the resolved destination before the transfer starts. If it
falls outside, the download is refused and nothing is written. A template
containing `..` or an absolute path is also rejected up front — when it is set
in the settings dialog, with `-t`, or through `FETCHLARK_OUTPUT_TEMPLATE`. Both
paths are resolved through symlinks first, so a symlinked destination works
normally while a symlink planted inside it cannot be used to escape.

A title cannot smuggle in a separator: yt-dlp replaces `/` and `\` inside field
values before they reach the template.

**Reserved names and awkward characters are rewritten.** Each path component is
sanitised on every platform, so a file written on Linux stays valid when it is
copied to Windows:

| Input | Result | Reason |
|---|---|---|
| `CON`, `NUL.mp4`, `COM1`, `LPT9.txt` | `CON_file`, `NUL_file.mp4`, … | Windows resolves these to devices, not files, whatever the extension |
| `Title...`, `Title   ` | `Title` | Windows silently drops trailing dots and spaces, which makes two names collide |
| A component over 200 UTF-8 bytes | Truncated, extension kept | Bounded for the file system, and never split mid-character |
| Control characters, including NUL | Removed | No file system accepts them |
| A component that sanitises to nothing | `untitled` | A name is still required |

### Example templates

| Template | Resulting file name |
|---|---|
| `%(title)s [%(id)s].%(ext)s` | `Openly Licensed Sample [PLACEHOLDER].mp4` |
| `%(id)s.%(ext)s` | `PLACEHOLDER.mp4` |
| `%(uploader)s/%(title)s.%(ext)s` | `Example Publisher/Openly Licensed Sample.mp4` |
| `%(upload_date>%Y-%m-%d)s %(title).60s.%(ext)s` | `2026-03-14 Openly Licensed Sample.mp4` |
| `%(extractor)s/%(autonumber)03d %(title)s [%(height)dp].%(ext)s` | `Generic/001 Openly Licensed Sample [1080p].mp4` |

---
