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
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError, UnsupportedError

from fetchlark import strings
from fetchlark.core.constants import EXTRACTOR_RETRIES, SOCKET_TIMEOUT_SECONDS
from fetchlark.core.errors import (
    DiskFull,
    DownloadFailed,
    NetworkError,
    UnsupportedURL,
)
from fetchlark.core.models import DownloadState, DownloadTask, ProgressUpdate
from fetchlark.core.postprocess import postprocessor_options

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[ProgressUpdate], None]

_NETWORK_HINTS = ("timed out", "connection", "temporary failure", "network", "unreachable")
_DISK_FULL_HINTS = ("no space left", "not enough space", "disk full", "errno 28")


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
    """Check a file-name template against yt-dlp's own parser.

    Args:
        template: An output template such as ``"%(title)s.%(ext)s"``.

    Returns:
        ``None`` when the template is valid, or a short description of the
        problem suitable for display next to the field.
    """
    if not template.strip():
        return strings.ERR_TEMPLATE_EMPTY
    problem = YoutubeDL.validate_outtmpl(template)
    return None if problem is None else str(problem)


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
    options = download_options(
        task,
        format_spec=format_spec,
        audio_only=audio_only,
        progress_hooks=[progress_hook],
        postprocessor_hooks=[postprocessor_hook],
    )

    logger.info("Starting download %s for %s", task.task_id, task.url)
    try:
        with YoutubeDL(options) as ydl:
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

    task.state = DownloadState.COMPLETED
    task.output_path = _resolve_output_path(task, payload)
    logger.info("Download %s completed: %s", task.task_id, task.output_path)
    return task


def _resolve_output_path(task: DownloadTask, payload: object) -> Path | None:
    """Read the finished file's path out of the extraction payload, if present."""
    if not isinstance(payload, dict):
        return None
    requested = payload.get("requested_downloads")
    if isinstance(requested, list) and requested:
        first = requested[0]
        if isinstance(first, dict) and first.get("filepath"):
            return Path(str(first["filepath"]))
    filename = payload.get("_filename")
    if filename:
        return Path(str(filename))
    return task.output_path
