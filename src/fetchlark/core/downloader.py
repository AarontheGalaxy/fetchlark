"""Download execution: progress reporting, cancellation and error translation.

One call to :func:`run_download` handles one task, start to finish, on the
calling thread. It knows nothing about queues, thread pools or widgets; the
presentation layers decide how many of these run at once.

Cancellation uses a :class:`threading.Event`. yt-dlp offers no cancel call, so
the event is checked from the progress hook and an internal exception unwinds
the download. A cancelled download leaves its ``.part`` file in place, which is
what allows :func:`run_download` to resume it later.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Final

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError, UnsupportedError

from fetchlark import strings
from fetchlark.core.constants import EXTRACTOR_RETRIES, SOCKET_TIMEOUT_SECONDS
from fetchlark.core.errors import (
    DiskFull,
    DownloadFailed,
    NetworkError,
    UnsafeOutputPath,
    UnsupportedURL,
)
from fetchlark.core.models import DownloadState, DownloadTask, ProgressUpdate
from fetchlark.core.paths import ensure_within, sanitize_component
from fetchlark.core.postprocess import postprocessor_options

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[ProgressUpdate], None]

_NETWORK_HINTS = ("timed out", "connection", "temporary failure", "network", "unreachable")
_DISK_FULL_HINTS = ("no space left", "not enough space", "disk full", "errno 28")
_TEMPLATE_FIELD_PLACEHOLDER = "X"


class _Cancelled(Exception):  # noqa: N818 - internal control flow, never surfaced
    """Raised inside a progress hook to unwind a cancelled download."""


def _to_int(value: object) -> int | None:
    """Coerce a yt-dlp numeric progress field to ``int``."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    return None


def _to_float(value: object) -> float | None:
    """Coerce a yt-dlp numeric progress field to ``float``."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def progress_from_hook(task_id: str, payload: dict[str, Any]) -> ProgressUpdate:
    """Translate one yt-dlp progress dictionary into a :class:`ProgressUpdate`.

    Args:
        task_id: Identifier of the task being reported on.
        payload: The mapping yt-dlp passes to a progress hook.

    Returns:
        An immutable sample safe to hand to another thread.
    """
    status = str(payload.get("status", ""))
    state = DownloadState.DOWNLOADING
    if status == "finished":
        state = DownloadState.POSTPROCESSING
    elif status == "error":
        state = DownloadState.FAILED

    total = _to_int(payload.get("total_bytes")) or _to_int(payload.get("total_bytes_estimate"))
    filename = payload.get("filename")
    return ProgressUpdate(
        task_id=task_id,
        state=state,
        downloaded_bytes=_to_int(payload.get("downloaded_bytes")) or 0,
        total_bytes=total,
        speed_bytes_per_second=_to_float(payload.get("speed")),
        eta_seconds=_to_int(payload.get("eta")),
        filename=str(filename) if filename else None,
    )


def download_options(
    task: DownloadTask,
    *,
    format_spec: str,
    audio_only: bool,
    progress_hooks: list[Callable[[dict[str, Any]], None]],
    postprocessor_hooks: list[Callable[[dict[str, Any]], None]],
) -> dict[str, Any]:
    """Build the yt-dlp options for one download.

    Args:
        task: The task being run; supplies the destination and the template.
        format_spec: Format specification from
            :func:`fetchlark.core.extractor.build_format_spec`.
        audio_only: Whether the result should contain audio alone.
        progress_hooks: Hooks yt-dlp calls during transfer.
        postprocessor_hooks: Hooks yt-dlp calls around post-processing.

    Returns:
        A complete options mapping, including post-processing options.
    """
    options: dict[str, Any] = {
        "format": format_spec,
        "outtmpl": task.output_template,
        "paths": {"home": str(task.destination)},
        "continuedl": True,
        "noprogress": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": SOCKET_TIMEOUT_SECONDS,
        "retries": EXTRACTOR_RETRIES,
        "logger": logger,
        "progress_hooks": progress_hooks,
        "postprocessor_hooks": postprocessor_hooks,
    }
    return options | postprocessor_options(audio_only=audio_only)


def validate_output_template(template: str) -> str | None:
    """Check a file-name template against yt-dlp's own parser and for escapes.

    A template may create subdirectories, so separators are allowed. What is
    not allowed is a literal that leaves the destination: an absolute path, or
    a ``..`` segment. Field values cannot introduce either, because yt-dlp
    replaces separators inside them, so inspecting the template's own text is
    sufficient here. The resolved path is checked again before the transfer
    starts, which is what catches anything this misses.

    Args:
        template: An output template such as ``"%(title)s.%(ext)s"``.

    Returns:
        ``None`` when the template is usable, or a short description of the
        problem suitable for display next to the field.
    """
    if not template.strip():
        return strings.ERR_TEMPLATE_EMPTY
    problem = YoutubeDL.validate_outtmpl(template)
    if problem is not None:
        return str(problem)

    # Replace each field with a placeholder rather than deleting it, so that
    # "%(uploader)s/%(title)s.%(ext)s" reads as "X/X.X" and not as "/.".
    literal = re.sub(r"%\([^)]*\)[^a-zA-Z]*[a-zA-Z]", _TEMPLATE_FIELD_PLACEHOLDER, template)
    parts = PureWindowsPath(literal).parts if "\\" in literal else PurePosixPath(literal).parts
    if PurePosixPath(literal).is_absolute() or PureWindowsPath(literal).is_absolute():
        return strings.ERR_TEMPLATE_ESCAPES
    if ".." in parts:
        return strings.ERR_TEMPLATE_ESCAPES
    return None


TEMPLATE_TEXT_FIELDS: Final = (
    "title",
    "alt_title",
    "uploader",
    "uploader_id",
    "channel",
    "channel_id",
    "creator",
    "playlist",
    "playlist_title",
    "playlist_id",
    "series",
    "season",
    "episode",
    "chapter",
    "id",
    "ext",
    "extractor",
    "extractor_key",
    "format_id",
    "format_note",
    "resolution",
)
"""Fields a file name template commonly interpolates.

Only these are sanitised. Rewriting every string in the payload would also
rewrite the description and the addresses, which are embedded as metadata and
used for the request itself.
"""


def sanitize_info_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Sanitise, in place, the payload fields that can reach a file name.

    yt-dlp expands the output template from this mapping, so rewriting the
    values here is what makes the resulting name safe — a title of ``CON``
    becomes ``CON_file`` before it is ever used as a name.

    Args:
        payload: An extraction payload, mutated in place.

    Returns:
        The same mapping, for convenience.
    """
    for field in TEMPLATE_TEXT_FIELDS:
        value = payload.get(field)
        if isinstance(value, str) and value:
            safe = sanitize_component(value)
            if safe != value:
                logger.info("Rewrote unsafe %s %r as %r", field, value, safe)
                payload[field] = safe
    return payload


def _classify(exc: Exception) -> Exception:
    """Map a yt-dlp exception onto a domain exception."""
    message = str(exc).lower()
    if isinstance(exc, UnsupportedError):
        return UnsupportedURL()
    if any(hint in message for hint in _DISK_FULL_HINTS):
        return DiskFull()
    if any(hint in message for hint in _NETWORK_HINTS):
        return NetworkError()
    return DownloadFailed()


def run_download(
    task: DownloadTask,
    *,
    format_spec: str,
    audio_only: bool = False,
    on_progress: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> DownloadTask:
    """Download one task on the calling thread.

    The task is mutated in place: its state, byte counters and, on success, its
    output path are updated. Partial files are left on disk when the download
    is cancelled so that a later call can continue from where it stopped.

    Args:
        task: The task to run.
        format_spec: Format specification to request.
        audio_only: Whether the result should contain audio alone.
        on_progress: Called with each progress sample, on this thread.
        cancel_event: Checked between samples; when set, the download stops and
            the task ends in :attr:`DownloadState.CANCELLED`.

    Returns:
        The same task object, updated.

    Raises:
        UnsupportedURL: No extractor handles the address.
        NetworkError: The transfer failed at the transport level.
        DiskFull: The destination volume ran out of space.
        DownloadFailed: Any other failure reported by yt-dlp.
    """
    cancel = cancel_event or threading.Event()

    def emit(update: ProgressUpdate) -> None:
        task.apply(update)
        if on_progress is not None:
            on_progress(update)

    def progress_hook(payload: dict[str, Any]) -> None:
        if cancel.is_set():
            raise _Cancelled
        emit(progress_from_hook(task.task_id, payload))

    def postprocessor_hook(payload: dict[str, Any]) -> None:
        if str(payload.get("status")) == "started":
            emit(
                ProgressUpdate(
                    task_id=task.task_id,
                    state=DownloadState.POSTPROCESSING,
                    downloaded_bytes=task.downloaded_bytes,
                    total_bytes=task.total_bytes,
                )
            )

    task.destination.mkdir(parents=True, exist_ok=True)
    task.state = DownloadState.DOWNLOADING
    task.error_message = None

    # yt-dlp calls the match filter with the payload it is about to download,
    # before any byte is written. That is the one place where the final path is
    # known and the transfer can still be refused.
    instance: list[YoutubeDL] = []
    rejected: list[Path] = []

    def match_filter(payload: dict[str, Any], *, incomplete: bool = False) -> str | None:
        sanitize_info_fields(payload)
        if not instance:
            return None
        candidate = Path(instance[0].prepare_filename(payload))
        try:
            ensure_within(task.destination, candidate)
        except UnsafeOutputPath:
            rejected.append(candidate)
            return strings.ERR_UNSAFE_OUTPUT_PATH
        return None

    options = download_options(
        task,
        format_spec=format_spec,
        audio_only=audio_only,
        progress_hooks=[progress_hook],
        postprocessor_hooks=[postprocessor_hook],
    )
    options["match_filter"] = match_filter

    logger.info("Starting download %s for %s", task.task_id, task.url)
    try:
        with YoutubeDL(options) as ydl:
            instance.append(ydl)
            payload = ydl.extract_info(task.url, download=True)
    except _Cancelled:
        logger.info("Download %s cancelled", task.task_id)
        task.state = DownloadState.CANCELLED
        return task
    except (DownloadError, ExtractorError, OSError) as exc:
        if cancel.is_set():
            logger.info("Download %s cancelled during transfer", task.task_id)
            task.state = DownloadState.CANCELLED
            return task
        error = _classify(exc)
        logger.exception("Download %s failed", task.task_id)
        task.state = DownloadState.FAILED
        task.error_message = str(error)
        raise error from exc

    if rejected:
        logger.error(
            "Download %s refused: %s escapes %s", task.task_id, rejected[0], task.destination
        )
        task.state = DownloadState.FAILED
        task.error_message = strings.ERR_UNSAFE_OUTPUT_PATH
        raise UnsafeOutputPath

    try:
        task.output_path = _resolve_output_path(task, payload)
    except UnsafeOutputPath:
        task.state = DownloadState.FAILED
        task.error_message = strings.ERR_UNSAFE_OUTPUT_PATH
        raise

    task.state = DownloadState.COMPLETED
    logger.info("Download %s completed: %s", task.task_id, task.output_path)
    return task


def _resolve_output_path(task: DownloadTask, payload: object) -> Path | None:
    """Read the finished file's path out of the payload and re-check it.

    Post-processing can rename the file -- audio extraction and merging both
    change the extension -- so the path reported at the end is not the one
    checked before the transfer. It is verified again here, which catches a
    post-processor that moved the file somewhere else entirely.

    Args:
        task: The task that has just finished.
        payload: Whatever ``extract_info`` returned.

    Returns:
        The finished file's path, or ``None`` when nothing was reported.

    Raises:
        UnsafeOutputPath: The reported path lies outside the destination.
    """
    if not isinstance(payload, dict):
        return None
    requested = payload.get("requested_downloads")
    if isinstance(requested, list) and requested:
        first = requested[0]
        if isinstance(first, dict) and first.get("filepath"):
            return ensure_within(task.destination, Path(str(first["filepath"])))
    filename = payload.get("_filename")
    if filename:
        return ensure_within(task.destination, Path(str(filename)))
    return task.output_path
