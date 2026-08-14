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

# --- Units ------------------------------------------------------------------

BYTES_PER_KIB: Final = 1024
SECONDS_PER_MINUTE: Final = 60
SECONDS_PER_HOUR: Final = 3600

# --- Process exit codes -----------------------------------------------------

EXIT_SUCCESS: Final = 0
EXIT_FAILURE: Final = 1
EXIT_FFMPEG_MISSING: Final = 3

# --- Command-line reporting -------------------------------------------------

PROGRESS_STEP_PERCENT: Final = 5.0
"""Minimum advance, in percentage points, between two printed progress lines."""
