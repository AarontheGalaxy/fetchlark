"""Tuning values and defaults shared by the headless layers.

Numeric literals belong here rather than inline at the point of use, so that a
reader can find every knob in one place.
"""

from __future__ import annotations

from typing import Final

# --- Networking -------------------------------------------------------------

SOCKET_TIMEOUT_SECONDS: Final = 30
"""Per-request socket timeout handed to yt-dlp."""

EXTRACTOR_RETRIES: Final = 3
"""How many times yt-dlp retries a failed fragment or request."""

# --- Queue behaviour --------------------------------------------------------

DEFAULT_CONCURRENCY: Final = 2
"""Number of downloads allowed to run at the same time by default."""

MIN_CONCURRENCY: Final = 1
MAX_CONCURRENCY: Final = 8

# --- Output -----------------------------------------------------------------

DEFAULT_OUTPUT_TEMPLATE: Final = "%(title)s [%(id)s].%(ext)s"
"""Default yt-dlp output template for finished files."""

# --- Format selection -------------------------------------------------------

AUDIO_ONLY_FORMAT_ID: Final = "audio-only"
"""Sentinel identifier for the synthetic audio-only entry in a format list."""

NO_CODEC: Final = "none"
"""Value yt-dlp uses for ``vcodec``/``acodec`` when a stream lacks that track."""

# --- Output path safety -----------------------------------------------------

RESERVED_DEVICE_NAMES: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{digit}" for digit in range(1, 10)}
    | {f"LPT{digit}" for digit in range(1, 10)}
)
"""Names Windows resolves to devices rather than files, whatever the extension.

Applied on every platform so that a file name written on Linux is still valid
when the same library is copied to Windows.
"""

RESERVED_NAME_SUFFIX: Final = "_file"
"""Appended to a reserved device name to make it an ordinary file name."""

MAX_COMPONENT_BYTES: Final = 200
"""Longest single path component, in UTF-8 bytes.

Most file systems allow 255; the margin leaves room for the ``.part`` suffix
yt-dlp appends while downloading and for a de-duplicating counter.
"""

FALLBACK_COMPONENT: Final = "untitled"
"""Used when sanitising leaves a path component empty."""

# --- Units ------------------------------------------------------------------

BYTES_PER_KIB: Final = 1024
PERCENT_SCALE: Final = 100.0
"""Full completion, as a percentage."""
MILLISECONDS: Final = 1000
"""Milliseconds in a second, for the Qt APIs that want them."""
SECONDS_PER_MINUTE: Final = 60
SECONDS_PER_HOUR: Final = 3600

# --- Process exit codes -----------------------------------------------------

EXIT_SUCCESS: Final = 0
"""Every address completed."""

EXIT_FAILURE: Final = 1
"""A generic failure, or at least one address did not complete."""

EXIT_USAGE: Final = 2
"""A usage error. Produced by argparse itself, listed here for documentation."""

EXIT_EXTRACTION_FAILED: Final = 3
"""Metadata could not be read for an address."""

EXIT_NETWORK_ERROR: Final = 4
"""The request failed at the transport level."""

EXIT_FFMPEG_MISSING: Final = 5
"""FFmpeg is required for the requested operation but is not on PATH."""

EXIT_INTERRUPTED: Final = 130
"""The user interrupted the run, by convention 128 + SIGINT."""

# --- Command-line reporting -------------------------------------------------

INTERRUPT_DRAIN_TIMEOUT_SECONDS: Final = 5.0
"""How long an interrupted run waits for downloads to notice the cancellation.

Cancellation is cooperative: a download only stops when it reaches its next
progress sample. A stalled transfer may never reach one, so the wait is bounded
and the run exits regardless once this elapses.
"""

PROGRESS_STEP_PERCENT: Final = 5.0
"""Minimum advance, in percentage points, between two printed progress lines."""
