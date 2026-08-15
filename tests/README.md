# The test suite

How this suite is built and how to add to it. For the commands that run it,
see [docs/development.md](../docs/development.md).

## The no-network rule

**The suite never opens a network connection.** Not "rarely", not "only for the
integration tests" — never. Every yt-dlp call is replaced by a double, so the
tests are deterministic, run in under two seconds, and pass on a machine with
no internet at all.

The rule is enforced, not merely stated. `conftest.py` holds an autouse
fixture, `no_network`, which replaces `socket.socket` and
`socket.create_connection` with a stub whose constructor raises:

```python
class _BlockedSocket:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError("The test suite must not open network connections.")
```

A test that reaches for the network therefore fails loudly with that message,
rather than quietly depending on a remote host being up. If you find yourself
wanting to disable it, the test needs redesigning: what you actually want to
check is almost always the options handed to yt-dlp, or the handling of what
yt-dlp returns — both of which are observable without a request.

## The two yt-dlp doubles

Both live in `conftest.py`, and both stand in for `yt_dlp.YoutubeDL` as a
context manager, recording the options they were constructed with and every
`extract_info` call they received.

| Double | Fixture | Patches | Use it when |
|---|---|---|---|
| `FakeYoutubeDL` | `fake_ydl` | `fetchlark.core.extractor.YoutubeDL` | Testing metadata extraction: what the extractor asked for, what it made of the answer, how it translated a failure |
| `FakeDownloadYoutubeDL` | `fake_download_ydl` | `fetchlark.core.downloader.YoutubeDL` | Testing a download: progress handling, cancellation, the match filter, error translation, the final path |

`FakeDownloadYoutubeDL` extends the first with a scripted progress sequence.
Each entry in `events` is passed to every registered progress hook before the
call returns, so the real hook code runs — including the cancellation check —
without a byte being transferred. It also implements `prepare_filename`, which
is what lets the containment check be exercised.

Both fixtures patch a **fresh subclass** each time, so class-level state set by
one test cannot leak into the next. Drive them through their class attributes:

| Attribute | Meaning |
|---|---|
| `payload` / `result` | What `extract_info` returns |
| `error` | An exception `extract_info` raises instead |
| `events` | Progress dictionaries replayed through the hooks (download double) |
| `filter_payload` | The payload handed to the match filter (download double) |
| `filename_override` | Forces `prepare_filename` to return a specific path (download double) |

`SAMPLE_PAYLOAD` is the shared realistic extraction result: four formats — a
storyboard with no tracks, one audio-only, and two video-only at different
heights, one reporting `filesize` and the other only `filesize_approx`. Every
awkward case the format code must handle is present in that one fixture, so
prefer extending it over inventing a new payload.

For graphical tests, `run_download` itself is monkeypatched instead, so the
queue, the signals and the widgets are exercised without touching the engine.

## Shared fixtures

Everything shared lives in `tests/conftest.py`:

| Fixture | Scope | Purpose |
|---|---|---|
| `no_network` | autouse, function | Blocks socket creation |
| `fake_ydl` | function | Extraction double |
| `fake_download_ydl` | function | Download double with a scripted progress sequence |
| `tmp_log_dir` | function | Redirects the log directory into `tmp_path` |
| `qtbot` | function | From pytest-qt; owns widget lifetimes |
| `tmp_path` | function | From pytest; a per-test directory |

## Where test-specific fixtures belong

**In the module that uses them.** A fixture used by one file stays in that
file; `conftest.py` is for what genuinely crosses modules. Current examples:

- `task` in `test_downloader.py` and `test_gui_queue.py` — a `DownloadTask`
  pointing at `tmp_path`
- `recorded_downloads` and `isolated_environment` in `test_cli.py`
- `force_exits` in `test_cli.py` — records forced exits instead of terminating
  the test process
- `PROPERTY_DESTINATION` in `test_paths.py` — a module-level directory, because
  a function-scoped fixture cannot be used from a hypothesis `@given` test

Move a fixture up to `conftest.py` only when a second module needs it.

## Adding a test for a new core function

Say you add a helper to `core/extractor.py`:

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

Note what it does *not* need: no fixture, no mock, no network. `FORMATS` is
derived from `SAMPLE_PAYLOAD` at import time. If a new function needs a mock to
be tested at all, that usually means it belongs closer to the yt-dlp boundary,
or that it should be split into a part that talks to yt-dlp and a part that
does the thinking.

Run just that file while you work:

```bash
uv run pytest tests/test_format_selection.py -v
```

## Property-based tests

`test_paths.py` uses [hypothesis](https://hypothesis.readthedocs.io/) to
generate hostile file names — traversal sequences, separators, Windows device
names, trailing dots and spaces, all four Unicode normalisation forms, and
lengths either side of the truncation boundary — and asserts that the sanitiser
and the containment check hold for every one of them. Reach for a property test
when a function must hold an invariant for *all* input, rather than produce a
specific answer for one.

## Concurrency tests

`test_gui_queue.py` exercises the queue with real threads. Two rules keep it
fast and deterministic:

- **No sleeps as synchronisation.** Use a `threading.Event`, `Semaphore` or
  `Barrier` with a timeout, or `qtbot.waitUntil`. A barrier of exactly N also
  proves that N workers ran at once, which a sleep never can.
- **Always pass a timeout.** A hung test should fail, not block the suite.
