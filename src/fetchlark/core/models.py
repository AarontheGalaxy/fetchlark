"""Immutable data structures describing media, formats and download tasks."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from fetchlark import strings
from fetchlark.core.constants import (
    AUDIO_ONLY_FORMAT_ID,
    BYTES_PER_KIB,
    NO_CODEC,
    PERCENT_SCALE,
    SECONDS_PER_HOUR,
    SECONDS_PER_MINUTE,
)

_SIZE_UNITS = ("B", "KiB", "MiB", "GiB", "TiB")


def format_size(num_bytes: int | None) -> str:
    """Render a byte count in binary units.

    Args:
        num_bytes: Size in bytes, or ``None`` when the size is not known.

    Returns:
        A string such as ``"12.4 MiB"``, or a placeholder when unknown.
    """
    if num_bytes is None or num_bytes < 0:
        return strings.SIZE_UNKNOWN
    size = float(num_bytes)
    for unit in _SIZE_UNITS:
        if size < BYTES_PER_KIB or unit == _SIZE_UNITS[-1]:
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} {unit}"
        size /= BYTES_PER_KIB
    raise AssertionError("unreachable")  # pragma: no cover


def format_duration(seconds: float | None) -> str:
    """Render a duration as ``H:MM:SS`` or ``M:SS``.

    Args:
        seconds: Duration in seconds, or ``None`` when not known.

    Returns:
        A clock-style string, or a placeholder when unknown.
    """
    if seconds is None or seconds < 0:
        return strings.DURATION_UNKNOWN
    total = int(seconds)
    hours, remainder = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(remainder, SECONDS_PER_MINUTE)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


@dataclass(frozen=True, slots=True)
class FormatOption:
    """One selectable stream, or the synthetic audio-only entry.

    Attributes:
        format_id: yt-dlp format identifier, or
            :data:`~fetchlark.core.constants.AUDIO_ONLY_FORMAT_ID`.
        extension: Container extension reported by the extractor.
        height: Vertical resolution in pixels, if the stream carries video.
        fps: Frames per second, if reported.
        filesize_bytes: Exact or estimated size, if reported.
        vcodec: Video codec name, or ``"none"`` for audio-only streams.
        acodec: Audio codec name, or ``"none"`` for silent streams.
        note: Free-form note from the extractor, shown as a hint.
    """

    format_id: str
    extension: str
    height: int | None = None
    fps: float | None = None
    filesize_bytes: int | None = None
    vcodec: str = NO_CODEC
    acodec: str = NO_CODEC
    note: str = ""

    @property
    def is_audio_only(self) -> bool:
        """Return whether this option produces a file with no video track."""
        return self.format_id == AUDIO_ONLY_FORMAT_ID or self.vcodec == NO_CODEC

    @property
    def label(self) -> str:
        """Return the display label for a selection control.

        Returns:
            For example ``"1080p (312.0 MiB)"`` or ``"Audio only"``.
        """
        if self.format_id == AUDIO_ONLY_FORMAT_ID:
            base = strings.FORMAT_AUDIO_ONLY
        elif self.height is not None:
            base = strings.FORMAT_RESOLUTION.format(height=self.height)
        elif self.is_audio_only:
            base = strings.FORMAT_AUDIO_ONLY
        else:
            base = strings.FORMAT_UNKNOWN_RESOLUTION
        return base + strings.FORMAT_SIZE_SUFFIX.format(size=format_size(self.filesize_bytes))


@dataclass(frozen=True, slots=True)
class MediaInfo:
    """Metadata for a single media item.

    Attributes:
        url: The address the user submitted.
        media_id: Extractor-assigned identifier.
        title: Human-readable title.
        uploader: Publisher name, when the extractor reports one.
        duration_seconds: Length in seconds, when known.
        thumbnail_url: Address of a preview image, when one is offered.
        formats: Selectable formats, best first.
        extractor: Name of the yt-dlp extractor that handled the address.
    """

    url: str
    media_id: str
    title: str
    uploader: str | None = None
    duration_seconds: float | None = None
    thumbnail_url: str | None = None
    formats: tuple[FormatOption, ...] = ()
    extractor: str = ""

    @property
    def duration_display(self) -> str:
        """Return the duration as a clock-style string."""
        return format_duration(self.duration_seconds)


class DownloadState(Enum):
    """Lifecycle states of a queued download."""

    QUEUED = "queued"
    EXTRACTING = "extracting"
    DOWNLOADING = "downloading"
    POSTPROCESSING = "postprocessing"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"

    @property
    def is_terminal(self) -> bool:
        """Return whether no further work will happen in this state."""
        return self in {DownloadState.COMPLETED, DownloadState.CANCELLED, DownloadState.FAILED}

    @property
    def is_active(self) -> bool:
        """Return whether the task currently occupies a worker slot."""
        return self in {
            DownloadState.EXTRACTING,
            DownloadState.DOWNLOADING,
            DownloadState.POSTPROCESSING,
        }


@dataclass(frozen=True, slots=True)
class ProgressUpdate:
    """One immutable progress sample, safe to hand to another thread.

    Attributes:
        task_id: Identifier of the task the sample belongs to.
        state: The task's state at the moment of the sample.
        downloaded_bytes: Bytes written so far.
        total_bytes: Expected total, when the server reports one.
        speed_bytes_per_second: Current transfer rate, when known.
        eta_seconds: Estimated seconds remaining, when known.
        filename: Path currently being written, when known.
    """

    task_id: str
    state: DownloadState
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed_bytes_per_second: float | None = None
    eta_seconds: int | None = None
    filename: str | None = None

    @property
    def percent(self) -> float | None:
        """Return completion as a percentage, or ``None`` if the total is unknown."""
        if not self.total_bytes:
            return None
        return min(PERCENT_SCALE, self.downloaded_bytes / self.total_bytes * PERCENT_SCALE)

    @property
    def speed_display(self) -> str:
        """Return the transfer rate as a human-readable string."""
        if self.speed_bytes_per_second is None:
            return strings.RATE_UNKNOWN
        return strings.RATE_TEMPLATE.format(size=format_size(int(self.speed_bytes_per_second)))

    @property
    def eta_display(self) -> str:
        """Return the remaining time as a clock-style string."""
        if self.eta_seconds is None:
            return strings.ETA_UNKNOWN
        return format_duration(self.eta_seconds)


@dataclass(slots=True)
class DownloadTask:
    """A queued download and its mutable progress.

    Attributes:
        url: Address to download.
        destination: Directory the finished file is written to.
        format_id: Selected format identifier.
        output_template: yt-dlp output template for the file name.
        title: Title shown in the queue, filled in after extraction.
        state: Current lifecycle state.
        downloaded_bytes: Bytes written so far.
        total_bytes: Expected total, when the server reports one.
        speed_bytes_per_second: Latest transfer rate sample.
        eta_seconds: Latest estimate of the time remaining.
        output_path: Final path on disk, set once the download completes.
        error_message: Short display message when ``state`` is ``FAILED``.
        task_id: Stable identifier used by the queue and the history table.
    """

    url: str
    destination: Path
    format_id: str
    output_template: str
    title: str = strings.TITLE_UNKNOWN
    state: DownloadState = DownloadState.QUEUED
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed_bytes_per_second: float | None = None
    eta_seconds: int | None = None
    output_path: Path | None = None
    error_message: str | None = None
    task_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    @property
    def percent(self) -> float | None:
        """Return completion as a percentage, or ``None`` if the total is unknown."""
        if not self.total_bytes:
            return None
        return min(PERCENT_SCALE, self.downloaded_bytes / self.total_bytes * PERCENT_SCALE)

    def apply(self, update: ProgressUpdate) -> None:
        """Copy a progress sample into this task.

        Args:
            update: The sample to apply. A sample belonging to another task is
                ignored, so a stale signal cannot corrupt the queue.
        """
        if update.task_id != self.task_id:
            return
        self.state = update.state
        self.downloaded_bytes = update.downloaded_bytes
        self.total_bytes = update.total_bytes
        self.speed_bytes_per_second = update.speed_bytes_per_second
        self.eta_seconds = update.eta_seconds
